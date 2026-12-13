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
    secret: String,
    slots: Mutex<Slots>,
    pending: Mutex<HashMap<String, Arc<Pending>>>,
    rpc_capacity: Semaphore,
    stop: tokio::sync::Notify,
    debug: bool,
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
        return Ok(Json(
            json!({"solved":solved,"flag":if solved{Some(if a.production{std::env::var("FLAG").unwrap()}else{"CHAINPIT{local_demo}".into()})}else{None}}),
        ));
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
        if a.production {
            return Node::launch(&a.p, &a.out, a.debug, stage, &mut stop).await;
        }
        *stage.lock().await = "compiling";
        let p = Project::load(a.p.file.clone(), false)?;
        let out = tokio::select! {
            _ = stop.changed() => anyhow::bail!("Launch stopped"),
            out = project::compile(&p) => out?,
        };
        Node::launch(&p, &out, a.debug, stage, &mut stop).await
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
async fn local(a: &App, op: &str) -> Result<Value> {
    match op {
        "stop" => {
            a.stop.notify_one();
            Ok(json!({"stopping":true}))
        }
        "reset" => {
            let (launch, cancelled) = Pending::new("compiling");
            {
                let mut pending = a.pending.lock().await;
                ensure!(
                    !pending.contains_key("local"),
                    "Deployment already in progress"
                );
                pending.insert("local".into(), launch.clone());
            }
            let app = a.clone();
            let result = tokio::spawn(async move {
                provision(&app, "local".into(), &launch.stage, cancelled).await
            })
            .await??;
            Ok(result.unwrap_or_else(|| json!({"stopped":true})))
        }
        "shell" | "receipts" => {
            let slot = a
                .slots
                .lock()
                .await
                .get("local")
                .cloned()
                .ok_or_else(|| anyhow::anyhow!("No running instance"))?;
            let node = slot.read().await;
            if op == "receipts" {
                Ok(node
                    .state
                    .get("receipts")
                    .cloned()
                    .unwrap_or_else(|| json!([])))
            } else {
                Ok(json!(node.file()))
            }
        }
        _ => anyhow::bail!("Unknown operation"),
    }
}
async fn control(State(a): State<App>, Path(op): Path<String>, h: HeaderMap) -> Reply {
    if a.production
        || h.get("x-chainpit-control")
            .is_none_or(|s| s != a.secret.as_str())
    {
        return Err(error(StatusCode::FORBIDDEN, "Local control only"));
    }
    local(&a, &op)
        .await
        .map(Json)
        .map_err(|e| error(StatusCode::BAD_REQUEST, &format!("{e:#}")))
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

async fn supervise(a: App, watch: bool) {
    let mut fingerprint = watch.then(|| project::fingerprint(&a.p).ok()).flatten();
    loop {
        tokio::time::sleep(Duration::from_secs(1)).await;
        reap(&a, true).await;
        if watch {
            let next = project::fingerprint(&a.p).ok();
            if next != fingerprint {
                fingerprint = next;
                if let Err(e) = local(&a, "reset").await {
                    tracing::error!("Reload failed. Current instance retained. {e:#}")
                }
            }
        }
    }
}
#[derive(Default)]
pub struct Options {
    pub production: bool,
    pub watch: bool,
    pub debug: bool,
    pub json: bool,
}

pub async fn run(p: Project, port: u16, options: Options) -> Result<()> {
    let Options {
        production,
        watch,
        debug,
        json,
    } = options;
    let https = std::env::var("CHAINPIT_HTTPS").unwrap_or_else(|_| "false".into());
    if production {
        ensure!(
            matches!(https.as_str(), "true" | "false"),
            "Set CHAINPIT_HTTPS to true or false"
        );
        ensure!(
            std::env::var("FLAG").is_ok_and(|v| !v.is_empty()),
            "Set FLAG for production"
        )
    }
    let listener =
        tokio::net::TcpListener::bind((if production { "0.0.0.0" } else { "127.0.0.1" }, port))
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
        https: https == "true",
        secret: token(),
        debug,
        slots: Mutex::default(),
        pending: Mutex::default(),
        rpc_capacity: Semaphore::new(32),
        stop: Default::default(),
    });
    let mut router = Router::new()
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
                    include_str!("../../web/player.js"),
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
        .route("/api/status", get(status))
        .route("/api/{op}", post(action))
        .route("/rpc/{id}", post(rpc))
        .route("/rpc/{id}/{*path}", get(aptos).post(aptos))
        .layer(DefaultBodyLimit::max(512 * 1024));
    let mut status = "ready";
    if !production {
        if local(&a, "reset").await?.get("error").is_some() {
            status = "setup_failed";
        }
        fs::create_dir_all(a.p.state())?;
        fs::write(
            a.p.state().join("control.json"),
            serde_json::to_vec(&json!({"port":port,"token":a.secret}))?,
        )?;
        router = router.route("/local/{op}", post(control));
    }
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
    let job = tokio::spawn(supervise(a.clone(), watch));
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
            let stops: Vec<_> = done
                .pending
                .lock()
                .await
                .values()
                .map(|p| p.cancel())
                .collect();
            for stop in stops {
                stop.closed().await;
            }
        })
        .await;
    let slots = std::mem::take(&mut *a.slots.lock().await);
    for s in slots.routes.into_values() {
        s.write().await.stop().await;
    }
    if !production {
        let _ = fs::remove_file(a.p.state().join("control.json"));
    }
    Ok(result?)
}
