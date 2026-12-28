#[cfg(feature = "dev")]
use anyhow::Context;
use anyhow::{Result, ensure};
#[cfg(feature = "dev")]
use clap::{Parser, Subcommand};
#[cfg(feature = "dev")]
use config::CHAINS;
use config::Project;
#[cfg(feature = "dev")]
use serde_json::{Value, json};
#[cfg(feature = "dev")]
use std::{fs, path::PathBuf};
#[path = "../../adapters/mod.rs"]
mod adapters;
#[path = "../../core/config.rs"]
mod config;
#[path = "../../gateway/mod.rs"]
mod gateway;
#[cfg(feature = "dev")]
mod image;
#[cfg(feature = "dev")]
mod output;
#[cfg(feature = "dev")]
mod player;
#[path = "../../core/project.rs"]
mod project;
#[path = "../../server/mod.rs"]
mod server;
#[cfg(feature = "dev")]
#[path = "../../testing/mod.rs"]
mod testing;
#[path = "../../core/workspace.rs"]
mod workspace;
#[cfg(feature = "dev")]
#[derive(Parser)]
#[command(
    version,
    about = "Build, host and play blockchain challenges",
    after_help = "Play:    chainpit play https://ctf.example.org\nAuthor:  chainpit new hello --chain evm"
)]
struct Cli {
    #[command(subcommand)]
    cmd: Action,
    /// Include diagnostics and verbose pytest output
    #[arg(long, short, global = true)]
    verbose: bool,
    /// Suppress normal command results
    #[arg(long, short, global = true)]
    quiet: bool,
    /// Print machine-readable results
    #[arg(long, global = true)]
    json: bool,
    /// Use a specific TOML file instead of searching parent directories
    #[arg(long, global = true)]
    config: Option<PathBuf>,
    /// Disable color in CLI messages
    #[arg(long, global = true)]
    no_color: bool,
}
#[cfg(feature = "dev")]
#[derive(Clone, Subcommand)]
enum Action {
    /// Create a player workspace and launch or attach to a challenge
    Play {
        url: Option<String>,
        /// Workspace folder (defaults to the challenge name)
        #[arg(long)]
        dir: Option<PathBuf>,
        /// Pick a chain for an offline workspace
        #[arg(long)]
        chain: Option<String>,
    },
    /// Connect a player workspace or restore its previous session
    Connect {
        #[arg(conflicts_with_all = ["from_json", "env"])]
        url: Option<String>,
        /// Import the browser's Copy as JSON file
        #[arg(long, conflicts_with = "env")]
        from_json: Option<PathBuf>,
        /// Use the browser's Copy as Bash environment
        #[arg(long)]
        env: bool,
    },
    /// Run your own solve.py and check completion
    Solve {
        script: Option<PathBuf>,
        /// Rerun the script on changes against the same live instance
        #[arg(long)]
        watch: bool,
    },
    /// Generate a new challenge
    New {
        name: PathBuf,
        #[arg(long, default_value = "evm")]
        chain: String,
    },
    /// Add missing files without overwriting existing files
    Init {
        #[arg(long)]
        chain: Option<String>,
        /// Add missing files without prompting
        #[arg(long, short)]
        yes: bool,
        /// List proposed additions without prompting or writing files
        #[arg(long, conflicts_with = "yes")]
        dry_run: bool,
    },
    /// Run a local challenge with automatic setup
    Run {
        /// Reload the challenge after a successful build
        #[arg(long)]
        watch: bool,
        #[arg(long, default_value_t = 8080)]
        port: u16,
    },
    /// Check author setup or player completion
    Check,
    /// Run workspace pytest tests or verify an author's reference solution
    Test {
        /// Run private solve.py on a fresh instance through the player API
        #[arg(long, conflicts_with = "filter")]
        player: bool,
        /// Select tests using a pytest keyword expression
        #[arg(short = 'k')]
        filter: Option<String>,
    },
    /// Keep failed deployments for local inspection
    Debug {
        #[arg(long, default_value_t = 8080)]
        port: u16,
    },
    /// Inspect the active author or player context in Python
    Shell,
    /// Print the latest development log
    Logs {
        /// Show confirmed setup transactions from the current development instance
        #[arg(long)]
        receipts: bool,
    },
    /// Show the active session. Author JSON includes private connection details
    Status,
    /// Rebuild and replace the local instance
    Reset,
    /// Stop the current player instance or local development server
    Stop,
    /// Inspect resolved settings or generate an editor schema
    Config {
        /// Show the project's chain defaults, or EVM outside a project
        #[arg(long, conflicts_with = "schema")]
        default: bool,
        /// Preview a specific chain without loading a project
        #[arg(long, requires = "default", conflicts_with = "config")]
        chain: Option<String>,
        #[arg(long)]
        schema: bool,
    },
    /// Package a challenge for Compose
    Build {
        /// Require startup checks and a verified completion test
        #[arg(long)]
        release: bool,
        /// Write a new Docker build context without contacting a Docker daemon
        #[arg(long, value_name = "DIRECTORY")]
        export: Option<PathBuf>,
    },
    /// Locate project tools, or check EVM prerequisites outside a project
    Doctor {
        /// Check a specific chain without loading a project
        #[arg(long, conflicts_with = "config")]
        chain: Option<String>,
    },
    /// Measure startup, memory, CPU, disk writes and cleanup
    Bench,
    /// List chain IDs and required engines
    Chains,
    #[command(hide = true)]
    Serve,
    #[command(name = "_fixture", hide = true)]
    Fixture,
}
#[cfg(feature = "dev")]
async fn local(file: PathBuf, cmd: &Action) -> Result<Value> {
    // A broken edit must not prevent inspecting or stopping the last good deployment.
    let root = file.parent().context("config path")?;
    let dir = root.join(".chainpit");
    if matches!(cmd, Action::Logs { receipts: false }) {
        return Ok(Value::String(
            fs::read_to_string(dir.join("run.log"))
                .context("Start chainpit run to create a log")?,
        ));
    }
    let mut timeout = 120;
    if matches!(cmd, Action::Reset) {
        let project = Project::load(file.clone(), false)?;
        timeout += project.cfg.instance.startup_timeout;
    }
    let state: Value = serde_json::from_slice(
        &fs::read(dir.join("control.json"))
            .context("No active development server. Start chainpit run first.")?,
    )?;
    let base = format!(
        "http://127.0.0.1:{}",
        state["port"].as_u64().context("Invalid port")?
    );
    let c = reqwest::Client::builder()
        .no_proxy()
        .redirect(reqwest::redirect::Policy::none())
        .timeout(std::time::Duration::from_secs(timeout))
        .build()?;
    if matches!(cmd, Action::Status) {
        return Ok(c
            .get(format!("{base}/api/status"))
            .send()
            .await?
            .json()
            .await?);
    }
    let op = match cmd {
        Action::Stop => "stop",
        Action::Reset => "reset",
        Action::Logs { receipts: true } => "receipts",
        _ => "shell",
    };
    let r = c
        .post(format!("{base}/local/{op}"))
        .header(
            "x-chainpit-control",
            state["token"].as_str().context("Invalid control file")?,
        )
        .send()
        .await
        .context("Local server unavailable, restart chainpit run")?;
    ensure!(r.status().is_success(), "{}", r.text().await?);
    let v: Value = r.json().await?;
    if matches!(cmd, Action::Shell) {
        let dir = tempfile::tempdir()?;
        let chain = v["chain"]
            .as_str()
            .context("Restart chainpit run to use the current shell")?;
        let context = v["context"].as_str().context("No shell available")?;
        ensure!(
            project::python_worker(root, chain, dir.path())?
                .args(["-c", include_str!("shell.py"), context])
                .status()
                .await?
                .success(),
            "Shell exited with an error"
        );
        return Ok(Value::Null);
    }
    Ok(v)
}
#[cfg(feature = "dev")]
async fn execute(a: Cli) -> Result<Value> {
    if let Some(result) = player::dispatch(&a).await? {
        return Ok(result);
    }
    let file = a.config.as_deref();
    let output = server::Options {
        json: a.json && !a.quiet,
        ..Default::default()
    };
    let cwd = std::env::current_dir()?;
    match &a.cmd {
        Action::New { name, chain } => {
            let created = project::scaffold(&cwd.join(name), chain, project::Scaffold::New)?;
            let next = format!("cd \"{}\" && chainpit run", name.display());
            return Ok(json!({"created":created,"next":next}));
        }
        Action::Init {
            chain,
            yes,
            dry_run,
        } => {
            use project::Scaffold;
            let existing = cwd.join("chainpit.toml");
            let chain = if existing.is_file() {
                let actual = Project::load(existing, true)?.cfg.chain;
                ensure!(
                    chain.as_ref().is_none_or(|requested| *requested == actual),
                    "chainpit.toml already selects {actual}. Omit --chain or edit the file first."
                );
                actual
            } else if let Some(c) = chain {
                c.clone()
            } else {
                project::detect(&cwd)?
            };
            if *dry_run {
                let planned = project::scaffold(&cwd, &chain, Scaffold::Preview)?;
                return Ok(json!({"planned": planned, "chain":chain}));
            }
            let mode = if *yes {
                Scaffold::Add
            } else {
                Scaffold::Prompt
            };
            let created = project::scaffold(&cwd, &chain, mode)?;
            return Ok(json!({"created":created,"chain":chain}));
        }
        Action::Chains => {
            let rows = CHAINS
                .iter()
                .map(|(chain, engine)| {
                    let status = if *chain == "evm" {
                        "primary"
                    } else {
                        "experimental"
                    };
                    json!({"chain":chain,"engine":engine,"status":status})
                })
                .collect::<Vec<_>>();
            return Ok(json!(rows));
        }
        Action::Config { schema: true, .. } => {
            return config::schema();
        }
        Action::Status | Action::Stop | Action::Reset | Action::Shell | Action::Logs { .. } => {
            return local(config::find(file)?, &a.cmd).await;
        }
        _ => {}
    }
    let p = match &a.cmd {
        Action::Config {
            default: true,
            chain,
            ..
        }
        | Action::Doctor { chain }
            if file.is_none() && (chain.is_some() || config::nearest(&cwd).is_none()) =>
        {
            Project::defaults(&cwd, chain.as_deref().unwrap_or("evm"))?
        }
        _ => Project::load(
            config::find(file)?,
            matches!(a.cmd, Action::Config { default: true, .. }),
        )?,
    };
    match a.cmd {
        Action::Run { watch, port } => {
            server::run(p, port, server::Options { watch, ..output }).await?
        }
        Action::Serve => {
            server::run(
                p,
                8080,
                server::Options {
                    production: true,
                    ..output
                },
            )
            .await?
        }
        Action::Debug { port } => {
            server::run(
                p,
                port,
                server::Options {
                    debug: true,
                    ..output
                },
            )
            .await?
        }
        Action::Config { .. } => {
            if a.json {
                return Ok(json!(p.cfg));
            }
            return Ok(Value::String(toml::to_string_pretty(&p.cfg)?));
        }
        Action::Test { player: true, .. } => {
            ensure!(
                p.root.join("solve.py").is_file(),
                "Add your private solve.py to the project."
            );
            server::run(
                p,
                0,
                server::Options {
                    reference: true,
                    ..Default::default()
                },
            )
            .await?;
            return Ok(json!({"solved":true}));
        }
        Action::Test { filter, .. } => {
            project::compile(&p).await?;
            return testing::tests(&p, filter, false, a.verbose).await;
        }
        Action::Check => return testing::check(&p, &project::compile(&p).await?).await,
        Action::Fixture => testing::fixture(&p).await?,
        Action::Doctor { .. } => {
            let mut tools = vec![p.engine(), "docker"];
            if let Some(build) = p.cfg.challenge.build.first() {
                tools.push(build);
            } else {
                match p.cfg.chain.as_str() {
                    "solana" | "cosmos" | "near" | "polkadot" => tools.push("cargo"),
                    "starknet" => tools.push("scarb"),
                    _ => {}
                }
            }
            if p.cfg.chain == "evm" {
                tools.push("forge");
            }
            let mut result = json!({});
            for n in tools {
                let path = project::tool(n);
                result[n] = if path.is_file() {
                    json!(path)
                } else {
                    json!("missing")
                };
            }
            let python = project::python(&p.root);
            result["python"] = if python.is_file() {
                json!(python)
            } else {
                json!("missing")
            };
            return Ok(result);
        }
        Action::Bench => return testing::bench(&p, &project::compile(&p).await?).await,
        Action::Build { release, export } => {
            return image::build(&p, release, export.as_deref()).await;
        }
        _ => unreachable!(),
    }
    Ok(Value::Null)
}
#[cfg(not(feature = "dev"))]
#[tokio::main(flavor = "multi_thread", worker_threads = 2)]
async fn main() -> Result<()> {
    if std::env::args().skip(1).eq(["--version"]) {
        println!("{}", project::runtime_id(env!("CHAINPIT_CHAIN")));
        return Ok(());
    }
    if std::env::args().skip(1).eq(["health"]) {
        let response = adapters::http()
            .get("http://127.0.0.1:8080/health")
            .timeout(std::time::Duration::from_secs(2))
            .send()
            .await?;
        ensure!(
            response.status() == 200 && response.text().await? == "ready",
            "Launcher unavailable"
        );
        return Ok(());
    }
    ensure!(
        std::env::args().skip(1).eq(["serve"]),
        "Runtime-only build. Use chainpit serve."
    );
    tracing_subscriber::fmt()
        .with_target(false)
        .with_ansi(false)
        .init();
    let p = Project::load(config::find(None)?, false)?;
    ensure!(
        env!("CHAINPIT_CHAIN") == p.cfg.chain,
        "Image chain mismatch"
    );
    server::run(
        p,
        8080,
        server::Options {
            production: true,
            ..Default::default()
        },
    )
    .await
}
#[cfg(feature = "dev")]
#[tokio::main(flavor = "multi_thread", worker_threads = 2)]
async fn main() {
    use clap::{CommandFactory, FromArgMatches};
    let machine = std::env::args_os().any(|x| x == "--json");
    let mut command = Cli::command();
    if machine || std::env::args_os().any(|x| x == "--no-color") {
        command = command.color(clap::ColorChoice::Never);
    }
    let a = match command
        .try_get_matches()
        .and_then(|m| Cli::from_arg_matches(&m))
    {
        Ok(args) => args,
        Err(error) if machine && error.use_stderr() => {
            eprintln!("{}", json!({"error":error.to_string()}));
            std::process::exit(error.exit_code());
        }
        Err(error) => error.exit(),
    };
    let quiet = a.quiet;
    let json = a.json;
    let logfile = if matches!(a.cmd, Action::Run { .. } | Action::Debug { .. }) {
        config::find(a.config.as_deref()).ok().and_then(|p| {
            let d = p.parent()?.join(".chainpit");
            fs::create_dir_all(&d).ok()?;
            fs::File::create(d.join("run.log")).ok()
        })
    } else {
        None
    };
    use tracing_subscriber::fmt::writer::MakeWriterExt;
    let writer = std::io::stderr.and(move || {
        logfile
            .as_ref()
            .and_then(|f| f.try_clone().ok())
            .map(Box::new)
            .map(|x| x as Box<dyn std::io::Write>)
            .unwrap_or_else(|| Box::new(std::io::sink()))
    });
    tracing_subscriber::fmt()
        .with_target(false)
        .with_ansi(false)
        .without_time()
        .with_writer(writer)
        .with_max_level(if quiet || (json && !a.verbose) {
            tracing::Level::ERROR
        } else if a.verbose {
            tracing::Level::DEBUG
        } else {
            tracing::Level::INFO
        })
        .init();
    let action = a.cmd.clone();
    match execute(a).await {
        Ok(v) if !quiet && !v.is_null() => {
            if json {
                println!("{v}")
            } else {
                output::print(&action, &v);
            }
        }
        Ok(_) => {}
        Err(e) => {
            if json {
                eprintln!("{}", json!({"error":format!("{e:#}")}))
            } else {
                eprintln!("chainpit: {e:#}")
            }
            std::process::exit(1)
        }
    }
}
