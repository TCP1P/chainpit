//! Cargo package discovery stays on the author's machine.
use crate::config::Challenge;
use anyhow::{Context, Result, ensure};
use serde::Deserialize;
use std::{fs, path::Path, process::Command};

#[derive(Deserialize)]
struct Metadata {
    packages: Vec<Package>,
}
#[derive(Deserialize)]
struct Package {
    name: String,
    targets: Vec<Target>,
    #[cfg(feature = "dev")]
    dependencies: Vec<Dependency>,
}
#[cfg(feature = "dev")]
#[derive(Deserialize)]
struct Dependency {
    name: String,
}
#[derive(Deserialize)]
struct Target {
    name: String,
    crate_types: Vec<String>,
}

fn manifest(root: &Path) -> Result<Option<toml::Table>> {
    let file = root.join("Cargo.toml");
    if !file.is_file() {
        return Ok(None);
    }
    Ok(Some(
        toml::from_str(&fs::read_to_string(&file)?)
            .with_context(|| format!("Invalid {}", file.display()))?,
    ))
}

fn members(root: &Path, manifest: &toml::Table) -> Result<Option<Vec<Package>>> {
    if !cfg!(feature = "dev")
        || manifest
            .get("workspace")
            .and_then(|w| w.get("members"))
            .is_none()
    {
        return Ok(None);
    }
    let result = Command::new("cargo")
        .args([
            "metadata",
            "--offline",
            "--no-deps",
            "--format-version",
            "1",
        ])
        .current_dir(root)
        .env_remove("FLAG")
        .output()
        .context("Install Cargo to discover workspace members")?;
    ensure!(
        result.status.success(),
        "Cannot read Cargo workspace. Check cargo metadata --offline --no-deps or set challenge.build and challenge.artifacts.\n{}",
        String::from_utf8_lossy(&result.stderr)
    );
    Ok(Some(
        serde_json::from_slice::<Metadata>(&result.stdout)?.packages,
    ))
}

#[cfg(feature = "dev")]
pub fn detect(root: &Path, options: &mut Vec<&'static str>) -> Result<()> {
    let Some(manifest) = manifest(root)? else {
        return Ok(());
    };
    let mut consider = |name: &str| {
        let chain = match name {
            "near-sdk" => "near",
            "cosmwasm-std" => "cosmos",
            "pallet-revive" | "pallet-contracts-uapi" => "polkadot",
            "pinocchio" | "solana-program" | "anchor-lang" => "solana",
            _ => return,
        };
        if !options.contains(&chain) {
            options.push(chain);
        }
    };
    if let Some(packages) = members(root, &manifest)? {
        for dep in packages.iter().flat_map(|p| &p.dependencies) {
            consider(&dep.name);
        }
    } else if let Some(deps) = manifest.get("dependencies").and_then(|v| v.as_table()) {
        for (name, spec) in deps {
            consider(spec.get("package").and_then(|v| v.as_str()).unwrap_or(name));
        }
    }
    Ok(())
}

pub fn discover(root: &Path, chain: &str, challenge: &mut Challenge) -> Result<()> {
    if !challenge.build.is_empty() || !challenge.artifacts.is_empty() {
        return Ok(());
    }
    let Some(manifest) = manifest(root)? else {
        return Ok(());
    };
    let (name, package) = if let Some(packages) = members(root, &manifest)? {
        let mut contracts = packages.iter().flat_map(|p| {
            p.targets
                .iter()
                .filter(|t| t.crate_types.iter().any(|kind| kind == "cdylib"))
                .map(|t| (t.name.clone(), Some(p.name.clone())))
        });
        let Some(only) = contracts.next() else {
            return Ok(());
        };
        ensure!(
            contracts.next().is_none(),
            "Multiple cdylib targets in Cargo.toml. Set challenge.build and challenge.artifacts to select a package."
        );
        only
    } else {
        let Some(lib) = manifest.get("lib") else {
            return Ok(());
        };
        if !lib
            .get("crate-type")
            .and_then(|v| v.as_array())
            .is_some_and(|types| types.iter().any(|v| v.as_str() == Some("cdylib")))
        {
            return Ok(());
        }
        let name = lib
            .get("name")
            .or_else(|| manifest.get("package")?.get("name"))
            .and_then(|v| v.as_str())
            .context("Set package.name or lib.name in Cargo.toml")?
            .replace('-', "_");
        (name, None)
    };
    ensure!(
        !name.is_empty() && name.chars().all(|c| c == '_' || c.is_alphanumeric()),
        "Invalid library name in Cargo.toml"
    );
    if chain == "solana" && root.join("Anchor.toml").is_file() {
        challenge.build = vec!["anchor".into(), "build".into()];
        challenge.artifacts.push(format!("target/deploy/{name}.so"));
        return Ok(());
    }
    if chain == "solana" && crate::project::tool("cargo-build-sbf").is_file() {
        challenge.build = vec!["cargo".into(), "build-sbf".into()];
        if package.is_some() {
            challenge.build.push("--workspace".into());
        }
        challenge.artifacts.push(format!("target/deploy/{name}.so"));
        return Ok(());
    }
    let (target, extension) = if chain == "solana" {
        ("sbpf-solana-solana", "so")
    } else {
        ("wasm32-unknown-unknown", "wasm")
    };
    challenge.build = [
        "cargo",
        "build",
        "--lib",
        "--release",
        "--target",
        target,
        "--target-dir",
        "target",
    ]
    .map(String::from)
    .into();
    if let Some(package) = package {
        challenge.build.extend(["--package".into(), package]);
    }
    challenge
        .artifacts
        .push(format!("target/{target}/release/{name}.{extension}"));
    Ok(())
}
