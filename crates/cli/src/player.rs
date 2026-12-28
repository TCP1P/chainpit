//! Route player commands before loading the author project.
use crate::{Action, Cli, config, project};
use anyhow::{Context, Result, bail, ensure};
use serde_json::{Value, json};
use std::{fs, path::Path, process::Stdio};

pub async fn dispatch(cli: &Cli) -> Result<Option<Value>> {
    let cwd = std::env::current_dir()?;
    if let Action::Play { url, dir, chain } = &cli.cmd {
        let args = json!({"command":"play","url":url,"dir":dir,"chain":chain});
        return worker(&cwd, args, cli.json || cli.quiet).await.map(Some);
    }
    let mut args = match &cli.cmd {
        Action::Connect {
            url,
            from_json,
            env,
        } => {
            let file = from_json.as_ref().map(|p| p.canonicalize()).transpose()?;
            json!({"command":"connect","url":url,"file":file,"env":env})
        }
        Action::Solve { script, watch } => {
            ensure!(!*watch || !cli.json, "Use --watch in interactive mode.");
            let script = script.as_ref().map(|p| p.canonicalize()).transpose()?;
            json!({"command":"solve","script":script,"watch":watch})
        }
        Action::Shell => json!({"command":"shell"}),
        Action::Check => json!({"command":"check"}),
        Action::Test { filter, .. } => json!({"command":"test","filter":filter}),
        Action::Status => json!({"command":"status"}),
        Action::Stop => json!({"command":"stop"}),
        _ => return Ok(None),
    };
    let file = cli.config.clone().or_else(|| config::nearest(&cwd));
    let player = file
        .as_ref()
        .and_then(|f| fs::read_to_string(f).ok())
        .and_then(|s| s.parse::<toml::Table>().ok())
        .filter(|doc| doc.get("mode").and_then(toml::Value::as_str) == Some("player"));
    let Some(manifest) = player else {
        ensure!(
            !matches!(cli.cmd, Action::Connect { .. } | Action::Solve { .. }),
            "Run chainpit play URL and enter the player workspace first."
        );
        return Ok(None);
    };
    let chain = manifest
        .get("chain")
        .and_then(toml::Value::as_str)
        .context("Set chain in the player manifest. Run chainpit chains for valid names.")?;
    ensure!(
        config::CHAINS.iter().any(|(id, _)| *id == chain),
        "Unknown player chain. Run chainpit chains."
    );
    args["chain"] = json!(chain);
    ensure!(
        !matches!(cli.cmd, Action::Test { player: true, .. }),
        "Use test --player in an author project, or solve in this workspace."
    );
    ensure!(
        !matches!(cli.cmd, Action::Shell) || !(cli.quiet || cli.json),
        "Use shell interactively."
    );
    let file = file.context("Missing player manifest")?.canonicalize()?;
    let root = file.parent().context("Missing workspace")?;
    worker(root, args, cli.quiet || cli.json).await.map(Some)
}

pub async fn worker(root: &Path, args: Value, silent: bool) -> Result<Value> {
    let temp = tempfile::tempdir()?;
    let result = temp.path().join("result.json");
    let mut cmd = project::python_worker(root, "player", temp.path())?;
    cmd.args(["-P", "-m", "chainpit._play"])
        .arg(args.to_string())
        .arg(&result)
        .env_remove("CHAINPIT_FLAG_FILE");
    if silent {
        cmd.stdout(Stdio::null()).stderr(Stdio::null());
    }
    ensure!(
        cmd.status()
            .await
            .context("Player mode requires Python 3.11 or newer.")?
            .success(),
        "Player worker exited. Check Python 3.11+ and the selected SDK extra."
    );
    let reply: Value = serde_json::from_slice(
        &fs::read(result).context("Player script exited without a result")?,
    )?;
    if let Some(error) = reply["error"].as_str() {
        bail!("{error}")
    }
    Ok(reply)
}
