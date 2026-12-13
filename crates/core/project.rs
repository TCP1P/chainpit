#[cfg(feature = "dev")]
use crate::config::CHAINS;
use crate::config::Project;
use anyhow::{Context, Result, bail, ensure};
#[cfg(feature = "dev")]
use std::io::Write;
use std::{
    fs,
    path::{Path, PathBuf},
    process::Stdio,
};
use tokio::process::Command;
include!(concat!(env!("OUT_DIR"), "/assets.rs"));

pub fn runtime_id(chain: &str) -> String {
    format!(
        "chainpit {} {chain} {}",
        env!("CARGO_PKG_VERSION"),
        env!("CHAINPIT_SOURCE")
    )
}

pub fn tool(name: &str) -> PathBuf {
    let exe = format!("{name}{}", std::env::consts::EXE_SUFFIX);
    if let Some(p) = std::env::var_os("PATH").and_then(|paths| {
        std::env::split_paths(&paths)
            .map(|p| p.join(&exe))
            .find(|p| p.is_file())
    }) {
        return p;
    }
    if let Some(home) = std::env::var_os("USERPROFILE").or_else(|| std::env::var_os("HOME")) {
        let foundry = PathBuf::from(home).join(".foundry/bin").join(&exe);
        if foundry.is_file() {
            return foundry;
        }
    }
    exe.into()
}
pub fn python(root: &Path) -> PathBuf {
    if let Some(p) = std::env::var_os("CHAINPIT_PYTHON") {
        return p.into();
    }
    let v = root.join(if cfg!(windows) {
        ".venv/Scripts/python.exe"
    } else {
        ".venv/bin/python"
    });
    if v.is_file() {
        v
    } else {
        tool(if cfg!(windows) { "python" } else { "python3" })
    }
}
pub fn sdk(base: &Path) -> Result<PathBuf> {
    let path = base.join("sdk");
    for (name, body) in ASSETS {
        if let Some(s) = name.strip_prefix("python/src/") {
            let target = path.join(s);
            fs::create_dir_all(target.parent().unwrap())?;
            fs::write(target, body)?;
        }
    }
    Ok(path)
}
pub fn ton_bridge() -> Result<PathBuf> {
    let bridge = std::env::var_os("CHAINPIT_TON")
        .map(PathBuf::from)
        .unwrap_or_else(|| {
            PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../adapters/ton/server.cjs")
        });
    ensure!(
        bridge.is_file(),
        "Set CHAINPIT_TON to the installed TON bridge"
    );
    // Node's module resolver expects a normal Windows path without the verbatim prefix.
    Ok(std::path::absolute(bridge)?)
}

pub fn py_command(p: &Project, dir: &Path) -> Result<Command> {
    python_worker(&p.root, &p.cfg.chain, dir)
}

pub fn python_worker(root: &Path, chain: &str, dir: &Path) -> Result<Command> {
    let mut cmd = Command::new(python(root));
    if chain == "ton" {
        cmd.env("CHAINPIT_TON", ton_bridge()?);
    }
    if cfg!(feature = "dev") {
        cmd.env("PYTHONPATH", sdk(dir)?);
    }
    cmd.current_dir(root)
        .env("PYTHONIOENCODING", "utf-8")
        .env_remove("FLAG")
        .kill_on_drop(true);
    Ok(cmd)
}
#[cfg(feature = "dev")]
pub fn detect(root: &Path) -> Result<String> {
    let mv = fs::read_to_string(root.join("Move.toml"))
        .unwrap_or_default()
        .to_lowercase();
    let mut options = vec![];
    for (name, marker) in [
        ("evm", "foundry.toml"),
        ("solana", "Anchor.toml"),
        ("starknet", "Scarb.toml"),
        ("ton", "tact.config.json"),
        ("bitcoin", "bitcoin.conf"),
    ] {
        if root.join(marker).is_file() {
            options.push(name);
        }
    }
    if root.join("contracts/Challenge.tolk").is_file() && !options.contains(&"ton") {
        options.push("ton");
    }
    crate::workspace::detect(root, &mut options)?;
    for k in ["sui", "aptos"] {
        if mv.contains(k) {
            options.push(k)
        }
    }
    ensure!(
        options.len() == 1,
        "Cannot infer a unique chain. Pass --chain (found {options:?})."
    );
    Ok(options[0].into())
}
#[cfg(feature = "dev")]
pub fn image_name(root: &Path, chain: &str) -> String {
    let slug: String = root
        .file_name()
        .unwrap_or_default()
        .to_string_lossy()
        .to_ascii_lowercase()
        .chars()
        .map(|c| if c.is_ascii_alphanumeric() { c } else { '-' })
        .collect();
    format!("chainpit-{chain}-{slug}:local")
}
#[cfg(feature = "dev")]
#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Scaffold {
    New,
    Preview,
    Prompt,
    Add,
}
#[cfg(feature = "dev")]
pub fn scaffold(root: &Path, chain: &str, mode: Scaffold) -> Result<Vec<String>> {
    let init = mode != Scaffold::New;
    ensure!(
        CHAINS.iter().any(|a| a.0 == chain),
        "Unknown chain: {chain}"
    );
    if !init {
        ensure!(
            !root.exists(),
            "{} exists. Use init to preserve existing files.",
            root.display()
        );
    }
    let prefix = format!("templates/{chain}/");
    let name = root.file_name().context("project name")?.to_string_lossy();
    let objective = match chain {
        "evm" | "starknet" => "Call finish() on the target contract from your player account.",
        "solana" => {
            "Send byte 0x01 to the program. Pass the writable state account first, then your player account as signer."
        }
        "bitcoin" => {
            "Spend the funding output on regtest. Pay at least 0.01 BTC to the target and include the displayed memo as UTF-8 in an OP_RETURN output."
        }
        "near" => "Call finish with {} on the target NEAR contract using your player account.",
        "cosmos" => "Send a {\"finish\":{}} execute message to the target CosmWasm contract.",
        "sui" => "Call practice::finish on the target package with your Challenge object.",
        "polkadot" => {
            "Sign a Contracts.call to the target Wasm contract with the single input byte 0x01."
        }
        "aptos" => "Call practice::finish on the target Move package with your player account.",
        "ton" => {
            "Send an internal message from Wallet V4 to the target contract. Use a 32-bit unsigned 1 as the body and attach 0.05 TON."
        }
        _ => unreachable!(),
    };
    let instructions = if init {
        String::new()
    } else {
        let network = if chain == "cosmos" {
            "\n[network]\nblock_time = 1\n"
        } else {
            ""
        };
        let (player, _) = crate::config::Config::default_balances(chain)?;
        format!(
            "objective = {objective:?}\n{network}\n\
             # Optional: uncomment both lines and edit the player's starting balance.\n\
             # [accounts.player]\n# balance = \"{player}\"\n"
        )
    };
    let mut files = vec![
        (
            "chainpit.toml",
            format!(
                "#:schema .chainpit.schema.json\nname = {}\nchain = \"{chain}\"\n{instructions}",
                toml::Value::String(name.to_string())
            ),
        ),
        (
            ".chainpit.schema.json",
            serde_json::to_string_pretty(&crate::config::schema()?)?,
        ),
    ];
    for (file, body) in ASSETS {
        let rel = file.strip_prefix("templates/common/").or_else(|| {
            if init {
                None
            } else {
                file.strip_prefix(&prefix)
            }
        });
        if let Some(rel) = rel {
            files.push((rel, body.replace("__IMAGE__", &image_name(root, chain))));
        }
    }
    files.retain(|(n, _)| !root.join(n).exists());
    let list = files.iter().map(|(n, _)| n.to_string()).collect::<Vec<_>>();
    if mode == Scaffold::Preview {
        return Ok(list);
    }
    if init && !list.is_empty() {
        eprintln!(
            "Add {} in {}. Existing files are preserved.",
            list.join(", "),
            root.display()
        );
        if mode == Scaffold::Prompt {
            use std::io::IsTerminal;
            ensure!(
                std::io::stdin().is_terminal(),
                "Pass --yes to add these files non-interactively"
            );
            eprint!("Continue? [y/N] ");
            std::io::stderr().flush()?;
            let mut answer = String::new();
            std::io::stdin().read_line(&mut answer)?;
            ensure!(answer.trim().eq_ignore_ascii_case("y"), "cancelled");
        }
    }
    for (n, body) in files {
        let f = root.join(n);
        fs::create_dir_all(f.parent().unwrap())?;
        fs::File::create_new(&f)?.write_all(body.as_bytes())?;
    }
    Ok(list)
}
pub async fn compile(p: &Project) -> Result<PathBuf> {
    let challenge = &p.cfg.challenge;
    if cfg!(feature = "dev")
        && let Some((program, args)) = challenge.build.split_first()
    {
        let mut command = Command::new(program);
        if p.cfg.chain == "ton" {
            command.env("CHAINPIT_TON", ton_bridge()?);
        }
        let output = command
            .args(args)
            .current_dir(&p.root)
            .env_remove("FLAG")
            .stdin(Stdio::null())
            .kill_on_drop(true)
            .output()
            .await
            .with_context(|| {
                format!("Could not start {program}. Check challenge.build and PATH.")
            })?;
        ensure!(
            output.status.success(),
            "{program} build failed\n{}{}",
            String::from_utf8_lossy(&output.stdout),
            String::from_utf8_lossy(&output.stderr)
        );
    }
    for artifact in &challenge.artifacts {
        crate::config::local(&p.root, artifact).with_context(|| {
            format!("Expected build artifact {artifact}. Check challenge.build.")
        })?;
    }
    if p.cfg.chain != "evm" {
        return Ok(p.root.clone());
    }
    if !cfg!(feature = "dev") {
        return Ok(p.root.join("out"));
    }
    let mut cmd = Command::new(tool("forge"));
    cmd.current_dir(&p.root)
        .env_remove("FLAG")
        .args(["build", "--out", "out", "--root", "."])
        .stdout(Stdio::piped())
        .kill_on_drop(true);
    let out = cmd
        .output()
        .await
        .context("Install Foundry (forge) and retry chainpit doctor")?;
    if !out.status.success() {
        bail!(
            "Foundry build failed\n{}{}",
            String::from_utf8_lossy(&out.stdout),
            String::from_utf8_lossy(&out.stderr)
        );
    }
    tracing::info!("Contracts compiled");
    Ok(p.root.join("out"))
}
#[cfg(feature = "dev")]
pub fn fingerprint(p: &Project) -> std::io::Result<u64> {
    use std::hash::{DefaultHasher, Hash, Hasher};
    fn walk(root: &Path, hash: &mut DefaultHasher) -> std::io::Result<()> {
        let mut entries: Vec<_> = fs::read_dir(root)?.collect::<std::io::Result<_>>()?;
        entries.sort_by_key(|e| e.file_name());
        for e in entries {
            if e.file_type()?.is_symlink() {
                continue;
            }
            if e.file_type()?.is_dir() {
                if !matches!(
                    e.file_name().to_str(),
                    Some("target" | "node_modules" | "__pycache__" | "out" | "cache" | "build")
                ) && (e.file_name() == ".cargo"
                    || !e.file_name().to_string_lossy().starts_with('.'))
                {
                    walk(&e.path(), hash)?;
                }
            } else if matches!(
                e.path().extension().and_then(|s| s.to_str()),
                Some(
                    "sol"
                        | "toml"
                        | "py"
                        | "rs"
                        | "move"
                        | "cairo"
                        | "json"
                        | "tact"
                        | "tolk"
                        | "cjs"
                        | "fc"
                        | "lock"
                )
            ) {
                e.path().hash(hash);
                e.metadata()?.modified()?.hash(hash);
            }
        }
        Ok(())
    }
    let mut h = DefaultHasher::new();
    walk(&p.root, &mut h)?;
    Ok(h.finish())
}
#[cfg(all(test, feature = "dev"))]
mod tests {
    use super::*;
    #[test]
    fn init_preserves_files() {
        let d = tempfile::tempdir().unwrap();
        let r = d.path();
        fs::write(r.join("foundry.toml"), "").unwrap();
        fs::write(r.join("compose.yaml"), "author").unwrap();
        let chain = detect(r).unwrap();
        scaffold(r, &chain, Scaffold::Add).unwrap();
        assert_eq!(
            fs::read_to_string(r.join("compose.yaml")).unwrap(),
            "author"
        );
        assert!(scaffold(r, &chain, Scaffold::Add).unwrap().is_empty());
    }
}
