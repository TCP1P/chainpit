use crate::{
    config::Project,
    project::{py_command, tool},
};
use anyhow::{Context, Result, bail, ensure};
use serde_json::{Value, json};
use std::{
    fs,
    path::{Path, PathBuf},
    process::Stdio,
    time::{Duration, Instant},
};
use tokio::{
    process::{Child, Command},
    time::{sleep, timeout},
};
mod evm;
mod native;

pub type Progress = tokio::sync::Mutex<&'static str>;

pub fn http() -> reqwest::Client {
    reqwest::Client::builder()
        .no_proxy()
        .redirect(reqwest::redirect::Policy::none())
        .timeout(Duration::from_secs(12))
        .build()
        .expect("local HTTP client")
}
pub fn token() -> String {
    hex::encode(rand::random::<[u8; 24]>())
}
pub struct Node {
    verifier: Option<(Project, tokio::sync::Semaphore)>,
    pub dir: tempfile::TempDir,
    pub child: Child,
    pub client: reqwest::Client,
    pub url: String,
    pub state: Value,
    pub id: String,
    pub birth: Instant,
    pub chain: String,
    pub ttl: u64,
    pub auth: Option<String>,
    pub error: Option<String>,
}
impl Node {
    pub fn file(&self) -> PathBuf {
        self.dir.path().join("context.json")
    }
    pub fn save(&self) -> Result<()> {
        Ok(fs::write(self.file(), serde_json::to_vec(&self.state)?)?)
    }
    pub fn public(&self) -> Value {
        let mut result = json!({"chain":self.chain,"player":self.state["accounts"]["player"],"target":self.state["target"],"published":self.state["published"],"ttl":self.ttl.saturating_sub(self.birth.elapsed().as_secs()),"rpc":format!("/rpc/{}",self.id)});
        if self.error.is_some() {
            result = json!({"error":"Local setup failed. Inspect chainpit logs."});
        } else if self.chain == "evm" {
            result["chainId"] = self.state["config"]["network"]["chain_id"].clone();
        }
        result
    }
    pub async fn forward(&self, request: &Value) -> Result<Value> {
        let mut req = self.client.post(&self.url).json(request);
        if let Some(a) = &self.auth {
            req = req.basic_auth("chainpit", Some(a));
        }
        let mut res = req.send().await?;
        let mut data = vec![];
        while let Some(chunk) = res.chunk().await? {
            ensure!(
                data.len() + chunk.len() <= 4 * 1024 * 1024,
                "RPC response too large"
            );
            data.extend_from_slice(&chunk);
        }
        Ok(serde_json::from_slice(&data)?)
    }
    pub async fn rpc(&self, method: &str, params: Value) -> Result<Value> {
        let resp = self
            .forward(&json!({"jsonrpc":"2.0","method":method,"params":params,"id":1}))
            .await?;
        if !resp["error"].is_null() {
            bail!("{method}: {}", resp["error"]["message"])
        }
        resp.get("result").cloned().context("Missing RPC result")
    }
    pub async fn solved(&self) -> Result<bool> {
        ensure!(self.error.is_none(), "Instance is not ready");
        if let Some((project, capacity)) = &self.verifier {
            let _permit = capacity
                .try_acquire()
                .context("Verification already running")?;
            let mut command = py_command(project, self.dir.path())?;
            command
                .args(["-m", "chainpit.bridge", "verify"])
                .arg(self.file())
                .stdin(Stdio::null());
            let seconds = project.cfg.instance.verify_timeout;
            let output = timeout(Duration::from_secs(seconds), command.output())
                .await
                .with_context(|| format!(
                    "verify(ctx) exceeded {seconds}s. Check the verifier or increase instance.verify_timeout."
                ))??;
            ensure!(
                output.status.success(),
                "Verification failed\n{}",
                String::from_utf8_lossy(&output.stderr)
            );
            let reply: Value =
                serde_json::from_slice(&output.stdout).context("Invalid verifier response")?;
            ensure!(reply["protocol"] == 1, "Verifier protocol mismatch");
            return reply["solved"]
                .as_bool()
                .context("verify(ctx) must return a boolean");
        }
        if self.chain == "evm" {
            evm::solved(self).await
        } else {
            native::solved(self).await
        }
    }
    #[cfg(feature = "dev")]
    pub async fn start(p: &Project, out: &Path, debug: bool) -> Result<Self> {
        let (_keep, mut stop) = tokio::sync::watch::channel(false);
        Self::launch(p, out, debug, &Progress::new("starting"), &mut stop).await
    }
    pub async fn launch(
        p: &Project,
        out: &Path,
        debug: bool,
        progress: &Progress,
        stop: &mut tokio::sync::watch::Receiver<bool>,
    ) -> Result<Self> {
        *progress.lock().await = "starting";
        let dir = tempfile::Builder::new().prefix("chainpit-").tempdir()?;
        let port = std::net::TcpListener::bind("127.0.0.1:0")?
            .local_addr()?
            .port();
        let url = format!("http://127.0.0.1:{port}");
        let chain = p.cfg.chain.clone();
        let auth = (chain == "bitcoin").then(token);
        let mut cmd = if chain == "evm" {
            evm::command(p, dir.path(), port)
        } else {
            tokio::select! {
                _ = stop.changed() => bail!("Launch stopped"),
                command = native::command(p, dir.path(), port, auth.as_deref()) => command?,
            }
        };
        let log = fs::File::create(dir.path().join("node.log"))?;
        let child = cmd
            .current_dir(dir.path())
            .env_remove("FLAG")
            .env("RAYON_NUM_THREADS", "1")
            .env("TOKIO_WORKER_THREADS", "2")
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(log)
            .kill_on_drop(true)
            .spawn()
            .with_context(|| format!("Could not start {}. Run chainpit doctor.", p.engine()))?;
        let mut node = Self {
            verifier: p
                .cfg
                .challenge
                .verify
                .as_ref()
                .map(|_| (p.clone(), tokio::sync::Semaphore::new(1))),
            dir,
            child,
            client: http(),
            url,
            state: Value::Null,
            id: token(),
            birth: Instant::now(),
            chain,
            ttl: p.cfg.instance.timeout,
            auth,
            error: None,
        };
        let limit = Duration::from_secs(p.cfg.instance.startup_timeout);
        let result = tokio::select! {
            _ = stop.changed() => {
                node.stop().await;
                bail!("Launch stopped")
            }
            result = timeout(limit, node.setup(p, out, progress)) => {
                result.context("Provisioning timed out").and_then(|s| s)
            }
        };
        if let Err(err) = result {
            if cfg!(feature = "dev") && debug && node.file().exists() {
                // The bridge saves completed transactions even if a later hook raises.
                if let Ok(data) = fs::read(node.file())
                    && let Ok(state) = serde_json::from_slice(&data)
                {
                    node.state = state;
                }
                tracing::error!("{err:#}. Instance retained for chainpit shell");
                node.error = Some(format!("{err:#}"));
            } else {
                node.stop().await;
                return Err(err);
            }
        }
        node.birth = Instant::now();
        Ok(node)
    }
    async fn setup(&mut self, p: &Project, out: &Path, progress: &Progress) -> Result<()> {
        loop {
            if let Some(code) = self.child.try_wait()? {
                let logs = fs::read_to_string(self.dir.path().join("node.log")).unwrap_or_default();
                bail!(
                    "{} exited ({code}): {}",
                    p.engine(),
                    logs.lines()
                        .rev()
                        .take(12)
                        .collect::<Vec<_>>()
                        .into_iter()
                        .rev()
                        .collect::<Vec<_>>()
                        .join("\n")
                )
            }
            if native::ready(self).await {
                break;
            }
            sleep(Duration::from_millis(90)).await;
        }
        tracing::info!("Simulator ready");
        *progress.lock().await = "initializing";
        self.state = if self.chain == "evm" {
            evm::setup(self, p, out).await?
        } else {
            native::setup(self, p).await?
        };
        self.state["allocations"] = json!(p.cfg.allocations()?);
        self.save()?;
        if p.cfg.challenge.deploy.is_some() || matches!(self.chain.as_str(), "solana" | "aptos") {
            *progress.lock().await = "deploying";
            let result = py_command(p, self.dir.path())?
                .args(["-m", "chainpit.bridge", "deploy"])
                .arg(self.file())
                .stdin(Stdio::null())
                .output()
                .await
                .context("Python setup failed. Install the SDK extras or set CHAINPIT_PYTHON.")?;
            if !result.status.success() {
                bail!(
                    "Deployment failed\n{}\nRun chainpit debug for inspection.",
                    String::from_utf8_lossy(&result.stderr)
                );
            }
            self.state = serde_json::from_slice(&fs::read(self.file())?)?;
            ensure!(self.state["protocol"] == 1, "Python SDK protocol mismatch");
        }
        *progress.lock().await = "verifying";
        if self.chain == "ton" {
            ensure!(
                self.rpc("chainpit_seal", json!({})).await? == true,
                "TON setup did not close"
            );
        }
        ensure!(
            self.state["accounts"]["player"]["address"]
                .as_str()
                .is_some_and(|v| !v.is_empty())
                && self.state["accounts"]["player"]["key"]
                    .as_str()
                    .is_some_and(|v| !v.is_empty())
                && self.state["target"].as_str().is_some_and(|v| !v.is_empty()),
            "Provisioning must return a funded player and target"
        );
        ensure!(
            !self.solved().await?,
            "Challenge is already solved after setup"
        );
        tracing::info!("Deployment confirmed, initial state unsolved");
        Ok(())
    }
    pub async fn stop(&mut self) {
        let _ = self.child.kill().await;
        let _ = self.child.wait().await;
    }
}
