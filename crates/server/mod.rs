use crate::{
    adapters::{Node, Progress, token},
    config::Project,
    gateway, project,
};
use anyhow::{Context, Result, ensure};
use axum::{
    Json, Router,
    extract::{DefaultBodyLimit, Path, State},
    http::{HeaderMap, StatusCode, header},
    response::{Html, IntoResponse, Response},
    routing::{get, post},
};
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::{collections::HashMap, fs, path::PathBuf, sync::Arc, time::Duration};
use tokio::sync::{Mutex, RwLock, Semaphore, watch};
#[cfg(feature = "dev")]
mod development;

type Slot = Arc<RwLock<Node>>;
type Reply = Result<Json<Value>, (StatusCode, String)>;
type App = Arc<Service>;
// Both indexes change under the same lock. RPC reads need only the target node.
#[derive(Default)]
struct Slots {
    sessions: HashMap<String, String>,
    routes: HashMap<String, Slot>,
}

impl Slots {
    fn get(&self, session: &str) -> Option<&Slot> {
        self.routes.get(self.sessions.get(session)?)
    }

    fn remove(&mut self, session: &str) -> Option<Slot> {
        self.routes.remove(&self.sessions.remove(session)?)
    }

    fn insert(&mut self, session: String, node: Node) -> Option<Slot> {
        let previous = self.remove(&session);
        self.sessions.insert(session, node.id.clone());
        self.routes
            .insert(node.id.clone(), Arc::new(RwLock::new(node)));
        previous
    }
}

struct Pending {
    stage: Progress,
    stop: watch::Sender<bool>,
}

impl Pending {
    fn new(stage: &'static str) -> (Arc<Self>, watch::Receiver<bool>) {
        let (stop, receiver) = watch::channel(false);
        let launch = Self {
            stage: Progress::new(stage),
            stop,
        };
        (Arc::new(launch), receiver)
    }

    fn cancel(&self) -> watch::Sender<bool> {
        let _ = self.stop.send(true);
        self.stop.clone()
    }
}

struct Service {
    p: Project,
    out: PathBuf,
    production: bool,
    https: bool,
    flag: FlagSource,
    secret: String,
    slots: Mutex<Slots>,
    pending: Mutex<HashMap<String, Arc<Pending>>>,
    rpc_capacity: Semaphore,
    stop: tokio::sync::Notify,
    #[cfg(feature = "dev")]
    debug: bool,
    #[cfg(feature = "dev")]
    watch: bool,
}

const MAX_FLAG_BYTES: u64 = 4 * 1024;

enum FlagSource {
    Demo,
    Environment(String),
    File(PathBuf),
}

impl FlagSource {
    fn production() -> Result<Self> {
        if let Some(value) = std::env::var_os("CHAINPIT_FLAG_FILE") {
            let path = PathBuf::from(value);
            ensure!(
                !path.as_os_str().is_empty(),
                "Set CHAINPIT_FLAG_FILE to a readable flag file"
            );
            let source = Self::File(path);
            source
                .read()
                .context("Read the configured CHAINPIT_FLAG_FILE")?;
            return Ok(source);
        }
        let value = std::env::var("FLAG").context("Set FLAG for production")?;
        ensure!(!value.is_empty(), "Set FLAG for production");
        Ok(Self::Environment(value))
    }

    fn read(&self) -> Result<String> {
        match self {
            Self::Demo => Ok("CHAINPIT{local_demo}".into()),
            Self::Environment(value) => Ok(value.clone()),
            Self::File(path) => {
                let metadata = fs::metadata(path)?;
                ensure!(metadata.is_file(), "Flag source is not a regular file");
                ensure!(metadata.len() <= MAX_FLAG_BYTES, "Flag file is too large");
                let value = fs::read_to_string(path)?.trim().to_string();
                ensure!(!value.is_empty(), "Flag file is empty");
                Ok(value)
            }
        }
    }
}
fn error(s: StatusCode, msg: &str) -> (StatusCode, String) {
    (s, msg.to_string())
}
fn session(a: &Service, h: &HeaderMap) -> Option<String> {
    if !a.production {
        return Some("local".into());
    }
    h.get("cookie")?
        .to_str()
        .ok()?
        .split(';')
        .find_map(|v| v.trim().strip_prefix("chainpit="))
        .filter(|s| s.len() == 48 && s.bytes().all(|c| c.is_ascii_hexdigit()))
        .map(str::to_string)
}
fn puzzle(a: &Service, sid: &str) -> String {
    if !a.production {
        return String::new();
    }
    hex::encode(Sha256::digest(format!("{}:{sid}", a.secret)))
}
async fn status(State(a): State<App>, h: HeaderMap) -> Response {
    let sid = session(&a, &h).unwrap_or_else(token);
    let launch = a.pending.lock().await.get(&sid).cloned();
    let slot = a.slots.lock().await.get(&sid).cloned();
    let mut value = json!({
        "name":a.p.cfg.name, "chain":a.p.cfg.chain, "objective":a.p.cfg.objective,
        "timeout":a.p.cfg.instance.timeout, "challenge":puzzle(&a,&sid),
        "development":!a.production
    });
    if let Some(launch) = launch {
        value["stage"] = json!(*launch.stage.lock().await);
    }
    if let Some(s) = slot {
        let n = s.read().await;
        if n.birth.elapsed().as_secs() < n.ttl {
            value["instance"] = n.public();
            if !a.production {
                let cfg = &n.state["config"];
                for k in ["name", "chain", "objective"] {
                    value[k] = cfg[k].clone();
                }
                value["timeout"] = json!(n.ttl);
            }
        }
    }
    let mut response = Json(value).into_response();
    if a.production {
        let secure = if a.https { "; Secure" } else { "" };
        response.headers_mut().insert(
            header::SET_COOKIE,
            format!("chainpit={sid}; HttpOnly; SameSite=Strict; Path=/{secure}")
                .parse()
                .unwrap(),
        );
    }
    response
}
fn owner(a: &Service, h: &HeaderMap) -> Result<String, (StatusCode, String)> {
    if h.get("x-chainpit").is_none_or(|v| v != "1") {
        return Err(error(StatusCode::FORBIDDEN, "Missing action header"));
    }
    session(a, h).ok_or_else(|| error(StatusCode::UNAUTHORIZED, "Reload the page"))
}
async fn action(
    State(a): State<App>,
    Path(op): Path<String>,
    h: HeaderMap,
    Json(body): Json<Value>,
) -> Reply {
    let key = owner(&a, &h)?;
    if op == "flag" {
        let slot = a
            .slots
            .lock()
            .await
            .get(&key)
            .cloned()
            .ok_or_else(|| error(StatusCode::NOT_FOUND, "Launch an instance first"))?;
        let n = slot.read().await;
        if n.birth.elapsed().as_secs() >= n.ttl {
            return Err(error(StatusCode::GONE, "Instance expired"));
        }
        let solved = n
            .solved()
            .await
            .map_err(|_| error(StatusCode::BAD_GATEWAY, "Could not verify chain state"))?;
        let flag = if solved {
            Some(
                a.flag
                    .read()
                    .map_err(|_| error(StatusCode::SERVICE_UNAVAILABLE, "Flag unavailable"))?,
            )
        } else {
            None
        };
        return Ok(Json(json!({"solved":solved,"flag":flag})));
    }
    if op == "stop" {
        // Stop both the visible instance and any replacement still being built.
        let pending = a.pending.lock().await;
        let stop = pending.get(&key).map(|p| p.cancel());
        let old = a.slots.lock().await.remove(&key);
        drop(pending);
        if let Some(s) = old {
            s.write().await.stop().await;
        }
        if let Some(tx) = stop {
            tx.closed().await;
        }
        return Ok(Json(json!({"stopped":true})));
    }
    if op != "start" {
        return Err(error(StatusCode::NOT_FOUND, "Unknown action"));
    }
    if a.production {
        let nonce = body["nonce"]
            .as_u64()
            .ok_or_else(|| error(StatusCode::BAD_REQUEST, "Proof required"))?;
        let digest = Sha256::digest(format!("{}:{nonce}", puzzle(&a, &key)));
        if digest[0] != 0 || digest[1] > 3 {
            return Err(error(StatusCode::FORBIDDEN, "Invalid proof"));
        }
    }
    let (launch, cancelled) = Pending::new("starting");
    // A player can retry between the countdown ending and the next cleanup tick.
    reap(&a, false).await;
    {
        let mut pending = a.pending.lock().await;
        let slots = a.slots.lock().await;
        if pending.contains_key(&key) || slots.get(&key).is_some() {
            return Err(error(
                StatusCode::CONFLICT,
                "Your instance is already running or starting.",
            ));
        }
        if slots.sessions.len() + pending.len() >= a.p.cfg.instance.max_instances {
            return Err(error(
                StatusCode::CONFLICT,
                "All instances are in use. Try again shortly.",
            ));
        }
        pending.insert(key.clone(), launch.clone());
    }
    // Own the launch task so a disconnected browser cannot leave a reservation behind.
    tokio::spawn(async move {
        match provision(&a, key, &launch.stage, cancelled).await {
            Ok(Some(info)) => Ok(Json(info)),
            Ok(None) => Err(error(StatusCode::CONFLICT, "Launch stopped.")),
            Err(e) => {
                if a.production {
                    // Author exceptions can contain private deployment inputs.
                    let stage = *launch.stage.lock().await;
                    tracing::error!(chain = %a.p.cfg.chain, stage, "Instance setup failed");
                } else {
                    tracing::error!("{e:#}");
                }
                Err(error(
                    StatusCode::SERVICE_UNAVAILABLE,
                    "Setup failed. Contact the organizer.",
                ))
            }
        }
    })
    .await
    .map_err(|_| error(StatusCode::INTERNAL_SERVER_ERROR, "Startup failed"))?
}

async fn flag_proof(State(a): State<App>) -> Reply {
    let flag = a
        .flag
        .read()
        .map_err(|_| error(StatusCode::SERVICE_UNAVAILABLE, "Flag unavailable"))?;
    Ok(Json(
        json!({"available":true,"sha256":hex::encode(Sha256::digest(flag.as_bytes()))}),
    ))
}
async fn route(a: &Service, id: &str) -> Option<tokio::sync::OwnedRwLockReadGuard<Node>> {
    let slot = a.slots.lock().await.routes.get(id)?.clone();
    let node = slot.read_owned().await;
    (node.error.is_none() && node.birth.elapsed().as_secs() < node.ttl).then_some(node)
}

async fn rpc(State(a): State<App>, Path(id): Path<String>, Json(v): Json<Value>) -> Reply {
    let _permit = a
        .rpc_capacity
        .try_acquire()
        .map_err(|_| error(StatusCode::TOO_MANY_REQUESTS, "Busy"))?;
    let n = route(&a, &id)
        .await
        .ok_or_else(|| error(StatusCode::NOT_FOUND, "No active instance"))?;
    gateway::rpc(&n, v)
        .await
        .map(Json)
        .map_err(|_| error(StatusCode::BAD_GATEWAY, "RPC unavailable"))
}
async fn aptos(
    State(a): State<App>,
    Path((id, path)): Path<(String, String)>,
    req: axum::extract::Request,
) -> Response {
    let bad = || StatusCode::NOT_FOUND.into_response();
    let parts: Vec<_> = path.split('/').collect();
    if parts.iter().any(|s| {
        s.is_empty()
            || !s
                .bytes()
                .all(|b| b.is_ascii_alphanumeric() || b"_:-".contains(&b))
    }) {
        return bad();
    }
    let allowed = match req.method().as_str() {
        "GET" => matches!(
            parts.as_slice(),
            ["v1"]
                | ["v1", "accounts", _, ..]
                | ["v1", "transactions", "by_hash", _]
                | ["v1", "estimate_gas_price"]
        ),
        "POST" => matches!(
            parts.as_slice(),
            ["v1", "transactions"]
                | ["v1", "transactions", "simulate" | "encode_submission"]
                | ["v1", "view"]
        ),
        _ => false,
    };
    if !allowed {
        return bad();
    }
    let Ok(_permit) = a.rpc_capacity.try_acquire() else {
        return StatusCode::TOO_MANY_REQUESTS.into_response();
    };
    let Some(n) = route(&a, &id).await else {
        return bad();
    };
    if n.chain != "aptos" {
        return bad();
    }
    let mut url = format!("{}/{path}", n.url);
    if let Some(q) = req.uri().query() {
        url.push('?');
        url.push_str(q)
    }
    let mut request = n.client.request(req.method().clone(), url);
    for name in [header::CONTENT_TYPE, header::ACCEPT] {
        if let Some(v) = req.headers().get(&name) {
            request = request.header(name, v);
        }
    }
    let Ok(body) = axum::body::to_bytes(req.into_body(), 512 * 1024).await else {
        return StatusCode::PAYLOAD_TOO_LARGE.into_response();
    };
    let Ok(mut res) = request.body(body).send().await else {
        return StatusCode::BAD_GATEWAY.into_response();
    };
    let status = res.status();
    let mut headers = HeaderMap::new();
    for (k, v) in res.headers() {
        if k == header::CONTENT_TYPE || k.as_str().starts_with("x-aptos-") {
            headers.insert(k, v.clone());
        }
    }
    let mut bytes = vec![];
    loop {
        match res.chunk().await {
            Ok(Some(data)) if bytes.len() + data.len() <= 4 * 1024 * 1024 => {
                bytes.extend_from_slice(&data)
            }
            Ok(None) => break,
            _ => return StatusCode::BAD_GATEWAY.into_response(),
        }
    }
    (status, headers, bytes).into_response()
}
async fn provision(
    a: &App,
    key: String,
    stage: &Progress,
    mut stop: watch::Receiver<bool>,
) -> Result<Option<Value>> {
    let result = async {
        #[cfg(feature = "dev")]
        if !a.production {
            return development::launch(a, stage, &mut stop).await;
        }
        Node::launch(&a.p, &a.out, false, stage, &mut stop).await
    }
    .await;
    // Recheck under the same lock as Stop, even if deployment finished first.
    let mut pending = a.pending.lock().await;
    pending.remove(&key);
    if *stop.borrow() {
        drop(pending);
        if let Ok(mut node) = result {
            node.stop().await;
        }
        return Ok(None);
    }
    let node = result?;
    let info = node.public();
    let old = a.slots.lock().await.insert(key, node);
    drop(pending);
    if let Some(slot) = old {
        slot.write().await.stop().await;
    }
    Ok(Some(info))
}
async fn reap(a: &Service, check_process: bool) {
    let entries: Vec<_> = {
        let slots = a.slots.lock().await;
        slots
            .sessions
            .iter()
            .map(|(session, id)| (session.clone(), slots.routes[id].clone()))
            .collect()
    };
    for (k, s) in entries {
        // A new launch only needs a shared read on a live instance.
        if !check_process {
            let n = s.read().await;
            if n.birth.elapsed().as_secs() < n.ttl {
                continue;
            }
        }
        let mut n = s.write().await;
        let expired = n.birth.elapsed().as_secs() >= n.ttl;
        if expired || !matches!(n.child.try_wait(), Ok(None)) {
            if !expired {
                tracing::warn!(chain = %n.chain, "Simulator exited before expiry");
            }
            n.stop().await;
            let mut slots = a.slots.lock().await;
            if slots.get(&k).is_some_and(|v| Arc::ptr_eq(&s, v)) {
                slots.remove(&k);
            }
        }
    }
}

async fn supervise(a: App) {
    #[cfg(feature = "dev")]
    let mut fingerprint = a.watch.then(|| project::fingerprint(&a.p).ok()).flatten();
    loop {
        tokio::time::sleep(Duration::from_secs(1)).await;
        reap(&a, true).await;
        #[cfg(feature = "dev")]
        if a.watch {
            let next = project::fingerprint(&a.p).ok();
            if next != fingerprint {
                fingerprint = next;
                if let Err(e) = development::reset(&a).await {
                    tracing::error!("Reload failed. Current instance retained. {e:#}")
                }
            }
        }
    }
}
#[derive(Default)]
pub struct Options {
    pub production: bool,
    #[cfg(feature = "dev")]
    pub reference: bool,
    pub watch: bool,
    #[cfg(feature = "dev")]
    pub debug: bool,
    pub json: bool,
}

async fn cancel_pending(a: &Service) {
    let stops: Vec<_> = a
        .pending
        .lock()
        .await
        .values()
        .map(|p| p.cancel())
        .collect();
    for stop in stops {
        stop.closed().await;
    }
}

async fn stop_instances(a: &Service) {
    let slots = std::mem::take(&mut *a.slots.lock().await);
    for slot in slots.routes.into_values() {
        slot.write().await.stop().await;
    }
}

pub async fn run(p: Project, port: u16, options: Options) -> Result<()> {
    #[cfg(not(feature = "dev"))]
    let reference = false;
    let Options {
        production,
        #[cfg(feature = "dev")]
        reference,
        watch,
        #[cfg(feature = "dev")]
        debug,
        json,
    } = options;
    let production = !cfg!(feature = "dev") || production || reference;
    let https = std::env::var("CHAINPIT_HTTPS").unwrap_or_else(|_| "false".into());
    let flag = if production && !reference {
        ensure!(
            matches!(https.as_str(), "true" | "false"),
            "Set CHAINPIT_HTTPS to true or false"
        );
        FlagSource::production()?
    } else {
        FlagSource::Demo
    };
    let listener = tokio::net::TcpListener::bind((
        if production && !reference {
            "0.0.0.0"
        } else {
            "127.0.0.1"
        },
        port,
    ))
    .await
    .with_context(|| {
        format!("Cannot listen on port {port}. Check for another service using it.")
    })?;
    let port = listener.local_addr()?.port();
    let out = if production {
        project::compile(&p).await?
    } else {
        PathBuf::new()
    };
    let a = Arc::new(Service {
        p,
        out,
        production,
        https: https == "true" && !reference,
        flag,
        secret: token(),
        #[cfg(feature = "dev")]
        debug,
        #[cfg(feature = "dev")]
        watch: watch && !production,
        slots: Mutex::default(),
        pending: Mutex::default(),
        rpc_capacity: Semaphore::new(32),
        stop: Default::default(),
    });
    let router = Router::new()
        .route(
            "/",
            get(|| async { Html(include_str!("../../web/index.html")) }),
        )
        .route(
            "/player.css",
            get(|| async {
                (
                    [(header::CONTENT_TYPE, "text/css; charset=utf-8")],
                    include_str!("../../web/player.css"),
                )
            }),
        )
        .route(
            "/player.js",
            get(|| async {
                (
                    [(header::CONTENT_TYPE, "text/javascript; charset=utf-8")],
                    concat!(
                        include_str!("../../web/proof.js"),
                        "\n",
                        include_str!("../../web/player.js")
                    ),
                )
            }),
        )
        .route(
            "/space-grotesk.woff2",
            get(|| async {
                (
                    [(header::CONTENT_TYPE, "font/woff2")],
                    include_bytes!("../../web/space-grotesk.woff2").as_slice(),
                )
            }),
        )
        .route(
            "/space-grotesk-OFL.txt",
            get(|| async { include_str!("../../web/space-grotesk-OFL.txt") }),
        )
        .route("/health", get(|| async { "ready" }))
        .route("/api/flag-proof", get(flag_proof))
        .route("/api/status", get(status))
        .route("/api/{op}", post(action))
        .route("/rpc/{id}", post(rpc))
        .route("/rpc/{id}/{*path}", get(aptos).post(aptos))
        .layer(DefaultBodyLimit::max(512 * 1024));
    let status = "ready";
    #[cfg(feature = "dev")]
    let (router, status) = if production {
        (router, status)
    } else {
        development::attach(&a, router, port).await?
    };
    let app = router
        .layer(axum::middleware::map_response(
            |mut response: Response| async move {
                response
                    .headers_mut()
                    .insert(header::CACHE_CONTROL, "no-store".parse().unwrap());
                response
                    .headers_mut()
                    .insert("referrer-policy", "no-referrer".parse().unwrap());
                response
            },
        ))
        .with_state(a.clone());
    #[cfg(feature = "dev")]
    if reference {
        return development::reference(a, listener, app).await;
    }
    let job = tokio::spawn(supervise(a.clone()));
    let url = format!("http://localhost:{port}");
    if json {
        println!(
            "{}",
            json!({"name":a.p.cfg.name,"chain":a.p.cfg.chain,
            "url":url,"status":status,"development":!production,"watch":watch})
        );
    } else {
        tracing::info!("Chainpit · {} · {url}\nPress Ctrl+C to stop.", a.p.cfg.name);
    }
    let done = a.clone();
    let result = axum::serve(listener, app)
        .with_graceful_shutdown(async move {
            #[cfg(unix)]
            let mut term =
                tokio::signal::unix::signal(tokio::signal::unix::SignalKind::terminate())
                    .expect("register SIGTERM handler");
            #[cfg(unix)]
            tokio::select! {
                _ = tokio::signal::ctrl_c() => {},
                _ = done.stop.notified() => {},
                _ = term.recv() => {},
            }
            #[cfg(not(unix))]
            tokio::select! {
                _ = tokio::signal::ctrl_c() => {},
                _ = done.stop.notified() => {},
            }
            // A watch rebuild can outlive its supervisor. Wait for its simulator
            // and temporary directory before shutting down the Tokio runtime.
            job.abort();
            let _ = job.await;
            cancel_pending(&done).await;
        })
        .await;
    stop_instances(&a).await;
    #[cfg(feature = "dev")]
    if !production {
        development::cleanup(&a);
    }
    Ok(result?)
}

#[cfg(test)]
mod tests {
    use super::FlagSource;

    #[test]
    fn file_flag_is_read_again_after_rotation() {
        let directory = tempfile::tempdir().unwrap();
        let path = directory.path().join("round-flag");
        std::fs::write(&path, "flag{round_one}\n").unwrap();
        let source = FlagSource::File(path.clone());
        assert_eq!(source.read().unwrap(), "flag{round_one}");

        std::fs::write(path, "flag{round_two}").unwrap();
        assert_eq!(source.read().unwrap(), "flag{round_two}");
    }

    #[test]
    fn file_flag_rejects_empty_and_oversized_values() {
        let directory = tempfile::tempdir().unwrap();
        let path = directory.path().join("round-flag");
        let source = FlagSource::File(path.clone());

        std::fs::write(&path, "\n").unwrap();
        assert!(source.read().is_err());
        std::fs::write(path, vec![b'x'; 4 * 1024 + 1]).unwrap();
        assert!(source.read().is_err());
    }
}
