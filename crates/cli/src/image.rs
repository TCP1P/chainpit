use crate::{config::Project, project, testing};
use anyhow::{Context, Result, ensure};
use serde_json::{Value, json};
use std::{fs, path::Path};
pub async fn build(p: &Project, release: bool, export: Option<&Path>) -> Result<Value> {
    if let Some(path) = export {
        ensure!(
            !path.try_exists()?,
            "{} exists. Choose a new directory.",
            path.display()
        );
    }
    let out = project::compile(p).await?;
    if release {
        testing::check(p, &out).await?;
        testing::tests(p, None, true, false).await?;
    }
    let temp;
    let root = if let Some(path) = export {
        fs::create_dir(path).with_context(|| format!("Cannot create {}", path.display()))?;
        path
    } else {
        temp = tempfile::tempdir()?;
        temp.path()
    };
    let chain = &p.cfg.chain;
    let tag = project::image_name(&p.root, chain);
    let base = std::env::var("CHAINPIT_BASE").unwrap_or_else(|_| {
        format!(
            "ghcr.io/tcp1p/chainpit-{chain}:{}",
            env!("CARGO_PKG_VERSION")
        )
    });
    ensure!(
        !base.is_empty()
            && base
                .chars()
                .all(|c| c.is_ascii_alphanumeric() || "./_-:@".contains(c)),
        "Invalid base image reference"
    );
    fs::write(root.join("chainpit.toml"), toml::to_string(&p.cfg)?)?;
    for rel in [
        p.cfg.challenge.deploy.as_ref(),
        p.cfg.challenge.verify.as_ref(),
        p.cfg.network.fixture.as_ref(),
    ]
    .into_iter()
    .flatten()
    .chain(p.cfg.challenge.before_deploy.iter())
    .chain(p.cfg.challenge.include.iter())
    .chain(p.cfg.challenge.artifacts.iter())
    {
        let path = crate::config::local(&p.root, rel)?;
        let relative = path.strip_prefix(p.root.canonicalize()?)?;
        ensure!(
            !relative
                .iter()
                .any(|v| v.eq_ignore_ascii_case("solve.py") || v.eq_ignore_ascii_case(".chainpit")),
            "Keep private solve.py and .chainpit files out of the runtime image"
        );
        let dst = root.join(relative);
        fs::create_dir_all(dst.parent().unwrap())?;
        fs::copy(path, dst)?;
    }
    if chain == "evm" {
        for entry in fs::read_dir(out)?.flatten() {
            if entry.file_name().to_string_lossy().ends_with(".t.sol") {
                continue;
            }
            if entry.path().extension().is_none_or(|v| v != "sol") || !entry.file_type()?.is_dir() {
                continue;
            }
            for f in fs::read_dir(entry.path())?.flatten() {
                if !f.file_type()?.is_file() || f.path().extension().is_none_or(|v| v != "json") {
                    continue;
                }
                let artifact: Value = serde_json::from_slice(&fs::read(f.path())?)?;
                let dest = root.join("out").join(entry.file_name());
                fs::create_dir_all(&dest)?;
                fs::write(
                    dest.join(f.file_name()),
                    serde_json::to_vec(
                        &json!({"abi":artifact["abi"],"bytecode":{"object":artifact["bytecode"]["object"]}}),
                    )?,
                )?;
            }
        }
    }
    let expected = project::runtime_id(chain);
    fs::write(
        root.join("Dockerfile"),
        format!(
            "FROM {base}\n\
             RUN test \"$(chainpit --version)\" = '{expected}' || \
             {{ echo 'Runtime mismatch. Set CHAINPIT_BASE to the matching {chain} image built from the same checkout as your CLI.' >&2; exit 1; }}\n\
             WORKDIR /challenge\nCOPY . .\n"
        ),
    )?;
    if export.is_some() {
        return Ok(json!({"context": root, "image": tag, "release": release}));
    }
    let result = tokio::process::Command::new("docker")
        .args(["build", "-t", &tag, "."])
        .current_dir(root)
        .status()
        .await?;
    ensure!(
        result.success(),
        "Docker build failed. Check chainpit doctor and CHAINPIT_BASE."
    );
    Ok(json!({"image":tag,"release":release}))
}
