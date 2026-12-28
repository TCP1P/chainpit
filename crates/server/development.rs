//! Author-only controls. This module is absent from chain runtime builds.
use super::{App, Pending, Reply, error, provision};
use crate::{
    adapters::{Node, Progress},
    config::Project,
    project,
};
use anyhow::{Result, ensure};
use axum::{
    Json, Router,
    extract::{Path, State},
    http::{HeaderMap, StatusCode},
    routing::post,
};
use serde_json::{Value, json};
use std::fs;
use tokio::sync::watch;

/// Use the ordinary public routes on loopback, without mounting author controls.
pub(super) async fn reference(
    a: App,
    listener: tokio::net::TcpListener,
    router: Router,
) -> Result<()> {
    let url = format!("http://{}", listener.local_addr()?);
    let test = async {
        let args = json!({"command":"reference","url":url});
        let reply = crate::player::worker(&a.p.root, args, true).await?;
        ensure!(
            reply["solved"] == true,
            "solve.py did not complete the challenge"
        );
        let nodes = a.slots.lock().await;
        ensure!(nodes.routes.len() == 1, "Expected one live player");
        let node = nodes.routes.values().next().unwrap().read().await;
        ensure!(
            node.birth.elapsed().as_secs() < node.ttl && node.solved().await?,
            "Server did not verify the solution"
        );
        Ok(())
    };
    let result = tokio::select! {
        done = test => done,
        _ = tokio::signal::ctrl_c() => Err(anyhow::anyhow!("Test interrupted")),
        done = axum::serve(listener,router) => done.map_err(Into::into),
    };
    super::cancel_pending(&a).await;
    super::stop_instances(&a).await;
    result
}

pub(super) async fn attach(
    a: &App,
    router: Router<App>,
    port: u16,
) -> Result<(Router<App>, &'static str)> {
    let status = if reset(a).await?.get("error").is_some() {
        "setup_failed"
    } else {
        "ready"
    };
    fs::create_dir_all(a.p.state())?;
    fs::write(
        a.p.state().join("control.json"),
        serde_json::to_vec(&json!({"port":port,"token":a.secret}))?,
    )?;
    Ok((router.route("/local/{op}", post(control)), status))
}

pub(super) fn cleanup(a: &App) {
    let _ = fs::remove_file(a.p.state().join("control.json"));
}

pub(super) async fn launch(
    a: &App,
    stage: &Progress,
    stop: &mut watch::Receiver<bool>,
) -> Result<Node> {
    *stage.lock().await = "compiling";
    let p = Project::load(a.p.file.clone(), false)?;
    let out = tokio::select! {
        _ = stop.changed() => anyhow::bail!("Launch stopped"),
        out = project::compile(&p) => out?,
    };
    Node::launch(&p, &out, a.debug, stage, stop).await
}

pub(super) async fn reset(a: &App) -> Result<Value> {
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
    let result =
        tokio::spawn(
            async move { provision(&app, "local".into(), &launch.stage, cancelled).await },
        )
        .await??;
    Ok(result.unwrap_or_else(|| json!({"stopped":true})))
}

async fn local(a: &App, op: &str) -> Result<Value> {
    match op {
        "stop" => {
            a.stop.notify_one();
            Ok(json!({"stopping":true}))
        }
        "reset" => reset(a).await,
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
                Ok(json!({"chain": node.chain, "context": node.file()}))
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
