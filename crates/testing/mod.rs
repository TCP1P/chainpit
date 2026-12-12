use crate::{adapters::Node, config::Project, project};
use anyhow::{Result, ensure};
use serde_json::{Value, json};
use std::{
    path::Path,
    time::{Duration, Instant},
};
pub async fn check(p: &Project, out: &Path) -> Result<Value> {
    let mut first = Node::start(p, out, false).await?;
    let key = first.state["accounts"]["player"]["address"].clone();
    first.stop().await;
    let mut second = Node::start(p, out, false).await?;
    ensure!(
        key != second.state["accounts"]["player"]["address"],
        "Player identity was reused on reset"
    );
    second.stop().await;
    let compiled = p.cfg.chain == "evm" || !p.cfg.challenge.build.is_empty();
    Ok(json!({
        "configuration":"pass", "build":if compiled { "pass" } else { "not required" },
        "player":"ready", "deployment":"pass", "completion_interface":"pass",
        "initial_state":"unsolved", "reset":"pass"
    }))
}
pub async fn fixture(p: &Project) -> Result<()> {
    use std::io::Write;
    let out = if std::env::var_os("CHAINPIT_PREBUILT").is_some() {
        p.root.join("out")
    } else {
        project::compile(p).await?
    };
    let mut n = Node::start(p, &out, false).await?;
    // Only automining Anvil instances can be restored to a stable block
    // between tests. All other engines use a fresh process per test.
    let mut snapshot = if n.chain == "evm" && p.cfg.network.block_time.is_none() {
        n.rpc("evm_snapshot", json!([])).await.ok()
    } else {
        None
    };
    println!("{}", n.file().display());
    loop {
        std::io::stdout().flush()?;
        let mut input = String::new();
        std::io::stdin().read_line(&mut input)?;
        match input.trim() {
            "verify" => println!(
                "{}",
                if n.solved().await? {
                    "solved"
                } else {
                    "unsolved"
                }
            ),
            "reset" => {
                let Some(id) = snapshot.take() else {
                    println!("fresh");
                    break;
                };
                ensure!(
                    n.rpc("evm_revert", json!([id])).await? == true,
                    "Fixture snapshot restore failed"
                );
                snapshot = Some(n.rpc("evm_snapshot", json!([])).await?);
                println!("restored");
            }
            _ => break,
        }
    }
    n.stop().await;
    Ok(())
}
pub async fn tests(
    p: &Project,
    filter: Option<String>,
    release: bool,
    verbose: bool,
) -> Result<Value> {
    let dir = tempfile::tempdir()?;
    let marker = dir.path().join("verified");
    let mut cmd = project::py_command(p, dir.path())?;
    cmd.args(["-m", "pytest", "-p", "chainpit.fixtures", "tests"])
        .env("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")
        .env("CHAINPIT_BIN", std::env::current_exe()?)
        .env("CHAINPIT_CONFIG", &p.file)
        .env("CHAINPIT_PREBUILT", "1");
    if release {
        cmd.env("CHAINPIT_COMPLETION", &marker);
    }
    if let Some(k) = filter {
        cmd.args(["-k", &k]);
    }
    if verbose {
        cmd.arg("-v");
    }
    let result = cmd.output().await?;
    let stdout = String::from_utf8_lossy(&result.stdout);
    let stderr = String::from_utf8_lossy(&result.stderr);
    ensure!(
        result.status.success(),
        "Author tests failed\n{stdout}{stderr}"
    );
    tracing::info!("{stdout}{stderr}");
    ensure!(
        !release || marker.exists(),
        "Release requires test_completion(challenge) reaching the verified completion condition"
    );
    Ok(json!({"tests":"pass"}))
}
fn directory_bytes(path: &Path) -> std::io::Result<u64> {
    let mut size = 0;
    for entry in std::fs::read_dir(path)? {
        let entry = entry?;
        let kind = entry.file_type()?;
        if kind.is_dir() {
            size += directory_bytes(&entry.path())?;
        } else if kind.is_file() {
            size += entry.metadata()?.len();
        }
    }
    Ok(size)
}

async fn image_bytes(p: &Project) -> Option<u64> {
    if let Ok(bytes) = std::env::var("CHAINPIT_IMAGE_BYTES") {
        return bytes.parse().ok();
    }
    let tag = project::image_name(&p.root, &p.cfg.chain);
    let mut cmd = tokio::process::Command::new(project::tool("docker"));
    cmd.args(["image", "inspect", "--format", "{{.Size}}", &tag])
        .kill_on_drop(true);
    let output = tokio::time::timeout(Duration::from_secs(4), cmd.output())
        .await
        .ok()?
        .ok()?;
    String::from_utf8(output.stdout).ok()?.trim().parse().ok()
}

fn sample(sys: &mut sysinfo::System, pids: &[sysinfo::Pid]) {
    // sysinfo 0.31 computes Linux CPU deltas only during a full refresh.
    let selection = if cfg!(target_os = "linux") {
        sysinfo::ProcessesToUpdate::All
    } else {
        sysinfo::ProcessesToUpdate::Some(pids)
    };
    sys.refresh_processes_specifics(
        selection,
        sysinfo::ProcessRefreshKind::new()
            .with_cpu()
            .with_memory()
            .with_disk_usage(),
    );
}

pub async fn bench(p: &Project, out: &Path) -> Result<Value> {
    let mut rows = vec![];
    let image = image_bytes(p).await;
    for count in [0, 1, 5] {
        if count > p.cfg.instance.max_instances {
            rows.push(json!({"instances":count,"skipped":"capacity"}));
            continue;
        }
        let mut nodes = vec![];
        let mut start = vec![];
        let mut sys = sysinfo::System::new();
        while nodes.len() < count {
            let t = Instant::now();
            nodes.push(Node::start(p, out, false).await?);
            start.push(t.elapsed().as_millis() as u64);
        }
        let mut pids = vec![sysinfo::Pid::from_u32(std::process::id())];
        for n in &nodes {
            pids.push(sysinfo::Pid::from_u32(n.child.id().unwrap()));
        }
        sample(&mut sys, &pids);
        let sampling = Instant::now();
        tokio::time::sleep(Duration::from_secs(2)).await;
        sample(&mut sys, &pids);
        let cpu_sample_ms = sampling.elapsed().as_millis() as u64;
        let mut processes = vec![];
        let mut disk = 0;
        let mut rss = 0;
        let mut cpu = 0.0;
        for (i, pid) in pids.iter().enumerate() {
            let process = sys
                .process(*pid)
                .ok_or_else(|| anyhow::anyhow!("Process exited during benchmark"))?;
            let bytes = if i == 0 {
                0
            } else {
                directory_bytes(nodes[i - 1].dir.path())?
            };
            disk += bytes;
            rss += process.memory();
            cpu += process.cpu_usage();
            processes.push(json!({
                "role": if i == 0 {"launcher"} else {"simulator"},
                "rss":process.memory(), "cpu":process.cpu_usage(),
                "written":process.disk_usage().total_written_bytes, "disk_bytes":bytes
            }));
        }
        let t = Instant::now();
        for node in &mut nodes {
            node.stop().await;
        }
        drop(nodes);
        rows.push(json!({
            "instances": count, "startup_ms": start, "processes": processes,
            "cleanup_ms":t.elapsed().as_millis() as u64,
            "rss_bytes":rss, "cpu_percent":cpu, "cpu_sample_ms":cpu_sample_ms, "disk_bytes":disk,
        }));
    }
    Ok(json!({
        "chain":p.cfg.chain, "samples":rows, "image_bytes": image,
        "binary_bytes":std::env::current_exe()?.metadata()?.len()
    }))
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn sampling_detects_cpu_activity() {
        let mut sys = sysinfo::System::new();
        let pid = sysinfo::Pid::from_u32(std::process::id());
        let busy = || {
            let start = Instant::now();
            while start.elapsed() < Duration::from_millis(350) {
                std::hint::spin_loop();
            }
        };
        busy();
        sample(&mut sys, &[pid]);
        busy();
        sample(&mut sys, &[pid]);
        assert!(sys.process(pid).unwrap().cpu_usage() > 0.0);
    }
    #[test]
    fn disk_footprint_includes_nested_state() {
        let dir = tempfile::tempdir().unwrap();
        std::fs::create_dir(dir.path().join("ledger")).unwrap();
        std::fs::write(dir.path().join("ledger/block"), [0; 256]).unwrap();
        std::fs::write(dir.path().join("log"), "ready").unwrap();
        assert_eq!(directory_bytes(dir.path()).unwrap(), 261);
    }
}
