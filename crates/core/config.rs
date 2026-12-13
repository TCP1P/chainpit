use anyhow::{Context, Result, ensure};
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use std::{
    collections::BTreeMap,
    fs,
    path::{Path, PathBuf},
};

pub const CHAINS: [(&str, &str); 10] = [
    ("evm", "anvil"),
    ("solana", "surfpool"),
    ("starknet", "starknet-devnet"),
    ("bitcoin", "bitcoind"),
    ("sui", "sui"),
    ("aptos", "aptos"),
    ("ton", "node"),
    ("cosmos", "wasmd"),
    ("polkadot", "substrate-contracts-node"),
    ("near", "near-sandbox"),
];

const TIMEOUT_MAX: u64 = 86_400;
const STARTUP_MAX: u64 = 1_800;
const VERIFY_MAX: u64 = 120;
const CAPACITY_MAX: u64 = 1_024;

#[cfg(feature = "dev")]
pub fn schema() -> Result<serde_json::Value> {
    use serde_json::json;
    let mut schema = serde_json::to_value(schemars::schema_for!(Config))?;
    let fields = &mut schema["properties"];
    fields["chain"]["enum"] = json!(CHAINS.map(|(name, _)| name));
    fields["name"]["pattern"] = json!(r"\S");
    fields["objective"]["maxLength"] = json!(500);
    fields["objective"]["pattern"] = json!(r"\S");
    let limits = &mut schema["$defs"]["Instance"]["properties"];
    for (key, max) in [
        ("timeout", TIMEOUT_MAX),
        ("startup_timeout", STARTUP_MAX),
        ("verify_timeout", VERIFY_MAX),
        ("max_instances", CAPACITY_MAX),
    ] {
        limits[key]["minimum"] = json!(1);
        limits[key]["maximum"] = json!(max);
    }
    let network = &mut schema["$defs"]["Network"]["properties"];
    for key in ["chain_id", "block_time"] {
        network[key]["minimum"] = json!(1);
    }
    schema["$defs"]["Account"]["properties"]["balance"]["pattern"] =
        json!(r"^\s*[0-9]+(?:\.[0-9]*)?(?:\s+[a-zA-Z]+)?\s*$");
    Ok(schema)
}

#[derive(Serialize, Deserialize, JsonSchema, Clone, Debug)]
#[serde(deny_unknown_fields)]
pub struct Config {
    pub name: String,
    pub chain: String,
    /// Short, public objective displayed above the connection details.
    pub objective: Option<String>,
    #[serde(default)]
    pub instance: Instance,
    #[serde(default)]
    pub network: Network,
    #[serde(default)]
    pub accounts: BTreeMap<String, Account>,
    #[serde(default)]
    pub challenge: Challenge,
    /// Author-defined values available to Python hooks as ctx.settings.
    #[serde(
        default,
        deserialize_with = "settings",
        skip_serializing_if = "BTreeMap::is_empty"
    )]
    pub settings: BTreeMap<String, serde_json::Value>,
}

// Preserve the same values across TOML, JSON and Python, including nested tables.
fn settings<'de, D: serde::Deserializer<'de>>(
    input: D,
) -> Result<BTreeMap<String, serde_json::Value>, D::Error> {
    fn normalize(value: &mut toml::Value) -> Result<(), &'static str> {
        match value {
            toml::Value::Datetime(date) => *value = toml::Value::String(date.to_string()),
            toml::Value::Float(f) if !f.is_finite() => return Err("use a finite number"),
            toml::Value::Table(t) => t.iter_mut().try_for_each(|(_, v)| normalize(v))?,
            toml::Value::Array(a) => a.iter_mut().try_for_each(normalize)?,
            _ => {}
        }
        Ok(())
    }
    use serde::de::Error;
    toml::Table::deserialize(input)?
        .into_iter()
        .map(|(key, mut value)| {
            normalize(&mut value).map_err(|e| D::Error::custom(format!("settings.{key}: {e}")))?;
            Ok((key, serde_json::to_value(value).map_err(D::Error::custom)?))
        })
        .collect()
}
#[derive(Serialize, Deserialize, JsonSchema, Clone, Debug)]
#[serde(default, deny_unknown_fields)]
pub struct Instance {
    pub timeout: u64,
    pub max_instances: usize,
    pub startup_timeout: u64,
    /// Maximum seconds per Python completion check, including interpreter startup.
    pub verify_timeout: u64,
}
impl Default for Instance {
    fn default() -> Self {
        Self {
            timeout: 1800,
            max_instances: 5,
            startup_timeout: 90,
            verify_timeout: 15,
        }
    }
}
#[derive(Serialize, Deserialize, JsonSchema, Clone, Debug, Default)]
#[serde(default, deny_unknown_fields)]
pub struct Network {
    pub chain_id: Option<u64>,
    pub hardfork: Option<String>,
    pub block_time: Option<u64>,
    pub fixture: Option<String>,
}
#[derive(Serialize, Deserialize, JsonSchema, Clone, Debug)]
#[serde(deny_unknown_fields)]
pub struct Account {
    pub balance: String,
}
#[derive(Serialize, Deserialize, JsonSchema, Clone, Debug, Default)]
#[serde(default, deny_unknown_fields)]
pub struct Challenge {
    /// Native build executable and arguments. Runs once on the author host.
    pub build: Vec<String>,
    /// Outputs of the native build to include in the challenge image.
    pub artifacts: Vec<String>,
    /// Trusted Python file exporting verify(ctx) -> bool.
    pub verify: Option<String>,
    /// Python files exporting setup(ctx), in order before deploy(ctx).
    pub before_deploy: Vec<String>,
    pub deploy: Option<String>,
    pub contract: Option<String>,
    pub check: Option<String>,
    pub python: Option<bool>,
    pub include: Vec<String>,
}

#[derive(Clone, Debug)]
pub struct Project {
    pub root: PathBuf,
    #[cfg(feature = "dev")]
    pub file: PathBuf,
    pub cfg: Config,
}
pub fn nearest(root: &Path) -> Option<PathBuf> {
    root.ancestors()
        .map(|p| p.join("chainpit.toml"))
        .find(|p| p.is_file())
}
pub fn find(file: Option<&Path>) -> Result<PathBuf> {
    if let Some(f) = file {
        return f
            .canonicalize()
            .with_context(|| format!("missing {}", f.display()));
    }
    nearest(&std::env::current_dir()?)
        .context("No chainpit.toml found. Run chainpit init or chainpit new NAME --chain evm.")
}
pub fn local(root: &Path, name: &str) -> Result<PathBuf> {
    let p = root
        .join(name)
        .canonicalize()
        .with_context(|| format!("missing {name}"))?;
    ensure!(
        p.starts_with(root.canonicalize()?) && p.is_file(),
        "{name} must be a file in the project"
    );
    Ok(p)
}
#[path = "funding.rs"]
mod funding;
pub fn amount(s: &str) -> Result<u128> {
    funding::units("evm", s)
}
// Preserve the TOML parser's own diagnostics. Semantic checks also need a
// source location for keys written with a table header or dotted syntax.
fn location(file: &Path, source: &str, key: &str) -> String {
    let mut scope = String::new();
    for (index, line) in source.lines().enumerate() {
        let line = line.split('#').next().unwrap_or("").trim();
        if let Some(table) = line.strip_prefix('[').and_then(|s| s.strip_suffix(']')) {
            scope = format!("{}.", table.trim());
        } else if let Some((label, _)) = line.split_once('=') {
            let path = format!("{}{}", scope, label.trim());
            if path == key || key.starts_with(&format!("{path}.")) {
                return format!("{}:{}: {key}", file.display(), index + 1);
            }
        }
    }
    format!("{}: {key}", file.display())
}

fn discover_package(root: &Path, chain: &str, challenge: &mut Challenge) -> Result<()> {
    let cairo = chain == "starknet";
    let path = root.join(if cairo { "Scarb.toml" } else { "Move.toml" });
    if !path.is_file() || !challenge.build.is_empty() || !challenge.artifacts.is_empty() {
        return Ok(());
    }
    let manifest: toml::Value = toml::from_str(&fs::read_to_string(&path)?)
        .with_context(|| format!("Invalid {}", path.display()))?;
    if cairo
        && manifest
            .get("target")
            .and_then(|t| t.get("starknet-contract"))
            .is_none()
    {
        return Ok(());
    }
    let Some(package) = manifest
        .get("package")
        .and_then(|v| v.get("name"))
        .and_then(|v| v.as_str())
    else {
        return Ok(());
    };
    let name =
        challenge
            .contract
            .as_deref()
            .unwrap_or(if cairo { "Challenge" } else { "practice" });
    ensure!(
        [package, name]
            .iter()
            .all(|s| !s.is_empty() && s.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'_')),
        "Invalid package or challenge.contract name in {}",
        path.display()
    );
    if !cairo {
        challenge.build = ["sui", "move", "build", "--skip-fetch-latest-git-deps"]
            .map(String::from)
            .into();
        challenge
            .artifacts
            .push(format!("build/{package}/bytecode_modules/{name}.mv"));
        return Ok(());
    }
    challenge.build = ["scarb", "--offline", "build"].map(String::from).into();
    challenge.artifacts = ["contract_class", "compiled_contract_class"]
        .map(|suffix| format!("target/dev/{package}_{name}.{suffix}.json"))
        .into();
    Ok(())
}

fn discover_move(root: &Path, include: &mut Vec<String>) -> Result<()> {
    fn collect(root: &Path, dir: &Path, files: &mut Vec<String>) -> Result<()> {
        for entry in fs::read_dir(dir)? {
            let entry = entry?;
            let path = entry.path();
            let kind = entry.file_type()?;
            if kind.is_dir() {
                collect(root, &path, files)?;
            } else if kind.is_file() && path.extension().is_some_and(|ext| ext == "move") {
                files.push(
                    path.strip_prefix(root)?
                        .to_string_lossy()
                        .replace('\\', "/"),
                );
            }
        }
        Ok(())
    }
    include.push("Move.toml".into());
    let sources = root.join("sources");
    if sources.is_dir() && !sources.is_symlink() {
        collect(root, &sources, include)?;
    }
    include.sort();
    include.dedup();
    Ok(())
}

impl Project {
    pub fn load(file: PathBuf, defaults: bool) -> Result<Self> {
        let src = fs::read_to_string(&file)?;
        Self::parse(file, src, defaults)
    }

    #[cfg(feature = "dev")]
    pub fn defaults(root: &Path, chain: &str) -> Result<Self> {
        ensure!(
            CHAINS.iter().any(|(id, _)| *id == chain),
            "Unknown chain '{chain}'. Run chainpit chains."
        );
        // Reuse normal validation and allocation defaults without writing a project.
        let src = format!("name = \"challenge\"\nchain = \"{chain}\"\n");
        Self::parse(root.join("chainpit.toml"), src, true)
    }

    fn parse(file: PathBuf, src: String, defaults: bool) -> Result<Self> {
        let root = file.parent().context("config path")?.to_owned();
        let mut cfg: Config = toml::from_str(&src).map_err(|e: toml::de::Error| {
            let msg = e.message();
            let mut hint = String::new();
            if let Some(bad) = msg
                .strip_prefix("unknown field `")
                .and_then(|s| s.split('`').next())
            {
                let candidates: Vec<_> = msg.split('`').skip(3).step_by(2).collect();
                if let Some(best) = candidates
                    .iter()
                    .min_by_key(|k| strsim::levenshtein(k, bad))
                {
                    hint = format!("Did you mean {best}?");
                }
            }
            anyhow::anyhow!("{}: {e}\n{hint}", file.display())
        })?;
        let at = |field: &str| location(&file, &src, field);
        ensure!(
            !cfg.name.trim().is_empty(),
            "{} cannot be empty",
            at("name")
        );
        ensure!(
            CHAINS.iter().any(|a| a.0 == cfg.chain),
            "{}: Unknown chain '{}'. Run chainpit chains",
            at("chain"),
            cfg.chain
        );
        if defaults {
            cfg.objective = None;
            cfg.settings.clear();
            cfg.instance = Instance::default();
            cfg.accounts.clear();
            cfg.network = Network::default();
            cfg.challenge = Challenge::default();
        }
        if matches!(cfg.chain.as_str(), "sui" | "aptos") {
            // A local validator network has substantially higher startup costs.
            let raw: toml::Table = toml::from_str(&src)?;
            let options = raw.get("instance").and_then(toml::Value::as_table);
            if defaults || options.is_none_or(|t| !t.contains_key("max_instances")) {
                cfg.instance.max_instances = 1;
            }
            if defaults || options.is_none_or(|t| !t.contains_key("startup_timeout")) {
                cfg.instance.startup_timeout = 240;
            }
        }
        let i = &cfg.instance;
        for (key, value, max) in [
            ("instance.timeout", i.timeout, TIMEOUT_MAX),
            (
                "instance.max_instances",
                i.max_instances as u64,
                CAPACITY_MAX,
            ),
            ("instance.startup_timeout", i.startup_timeout, STARTUP_MAX),
            ("instance.verify_timeout", i.verify_timeout, VERIFY_MAX),
        ] {
            ensure!(
                (1..=max).contains(&value),
                "{} must be 1–{max}, got {value}",
                at(key)
            );
        }
        let c = &mut cfg.challenge;
        if !defaults
            && c.python != Some(false)
            && c.verify.is_none()
            && c.check.is_none()
            && root.join("verify.py").is_file()
        {
            c.verify = Some("verify.py".into());
        }
        if !defaults && cfg.chain == "aptos" && root.join("Move.toml").is_file() {
            discover_move(&root, &mut c.include)?;
        }
        if !defaults
            && matches!(
                cfg.chain.as_str(),
                "cosmos" | "near" | "polkadot" | "solana"
            )
        {
            crate::workspace::discover(&root, &cfg.chain, c)?;
        }
        if !defaults && matches!(cfg.chain.as_str(), "starknet" | "sui") {
            discover_package(&root, &cfg.chain, c)?;
        }
        if !defaults
            && cfg.chain == "ton"
            && c.build.is_empty()
            && c.artifacts.is_empty()
            && root.join("contracts/Challenge.tolk").is_file()
            && root.join("build.cjs").is_file()
        {
            c.build = vec!["node".into(), "build.cjs".into()];
            c.artifacts = vec!["build/Challenge.boc".into()];
        }
        ensure!(
            c.build.first().is_none_or(|s| !s.trim().is_empty()),
            "{} needs an executable",
            at("challenge.build")
        );
        ensure!(
            c.verify.is_none() || c.check.is_none(),
            "{} conflicts with challenge.check. Choose one verifier",
            at("challenge.verify")
        );
        ensure!(
            cfg.objective
                .as_ref()
                .is_none_or(|v| !v.trim().is_empty() && v.chars().count() <= 500),
            "{} must contain 1–500 characters",
            at("objective")
        );
        ensure!(
            c.check.is_none() || cfg.chain == "evm",
            "{} requires the EVM adapter",
            at("challenge.check")
        );
        ensure!(
            c.contract.is_none() || matches!(cfg.chain.as_str(), "evm" | "starknet" | "sui"),
            "{} requires EVM, Starknet or Sui",
            at("challenge.contract")
        );
        if !defaults
            && c.python != Some(false)
            && c.deploy.is_none()
            && root.join("deploy.py").is_file()
        {
            c.deploy = Some("deploy.py".into());
        }
        ensure!(
            c.before_deploy.is_empty() || c.deploy.is_some(),
            "{} needs a deployment script. Add deploy.py or set challenge.deploy.",
            at("challenge.before_deploy")
        );
        for f in c
            .include
            .iter()
            .chain(c.before_deploy.iter())
            .chain(c.deploy.iter())
            .chain(c.verify.iter())
            .chain(cfg.network.fixture.iter())
            .chain(c.artifacts.iter())
        {
            let path = Path::new(f);
            ensure!(
                path.components()
                    .all(|s| matches!(s, std::path::Component::Normal(_)))
                    && !f.contains('\\'),
                "Use a relative project path with forward slashes: {f}"
            );
            ensure!(
                !path.components().any(|part| matches!(
                    part.as_os_str().to_str(),
                    Some(
                        "tests"
                            | "test"
                            | ".env"
                            | ".chainpit"
                            | ".git"
                            | "Dockerfile"
                            | "chainpit.toml"
                    )
                )),
                "Reserved or private file: {f}"
            );
            if !c.artifacts.contains(f) || c.build.is_empty() || f.is_empty() {
                local(&root, f)?;
            }
        }
        ensure!(
            c.python != Some(false) || (c.deploy.is_none() && c.verify.is_none()),
            "{} must be true for deploy or verify",
            at("challenge.python")
        );
        if cfg.chain == "evm" {
            cfg.network.chain_id.get_or_insert(31337);
            ensure!(
                cfg.network.chain_id != Some(0) && cfg.network.block_time != Some(0),
                "{} must be positive",
                at(if cfg.network.chain_id == Some(0) {
                    "network.chain_id"
                } else {
                    "network.block_time"
                })
            );
            let contract = c.contract.get_or_insert("Setup".into());
            ensure!(
                !contract.is_empty()
                    && contract
                        .bytes()
                        .all(|c| c.is_ascii_alphanumeric() || c == b'_'),
                "{} is not a valid contract name",
                at("challenge.contract")
            );
            let check = if c.verify.is_some() {
                "isSolved()"
            } else {
                c.check.get_or_insert("isSolved()".into()).as_str()
            };
            ensure!(
                check.ends_with("()")
                    && check.len() > 2
                    && check[..check.len() - 2]
                        .bytes()
                        .all(|c| c.is_ascii_alphanumeric() || c == b'_'),
                "{} must name a no-argument bool check such as isSolved()",
                at("challenge.check")
            );
        } else {
            for (key, set) in [
                ("network.chain_id", cfg.network.chain_id.is_some()),
                ("network.hardfork", cfg.network.hardfork.is_some()),
            ] {
                ensure!(!set, "{} requires EVM", at(key));
            }
            if let Some(file) = &cfg.network.fixture {
                ensure!(
                    cfg.chain == "solana",
                    "{} requires EVM or Solana",
                    at("network.fixture")
                );
                let snapshot: serde_json::Map<String, serde_json::Value> =
                    serde_json::from_slice(&fs::read(root.join(file))?)
                        .with_context(|| format!("{file} must be a Surfpool account map"))?;
                ensure!(
                    snapshot.values().all(|v| v.is_object()),
                    "{file} must contain complete offline accounts. Remote lookups are unavailable."
                );
            }
            if let Some(seconds) = cfg.network.block_time {
                ensure!(
                    cfg.chain == "cosmos",
                    "{} requires EVM or Cosmos",
                    at("network.block_time")
                );
                ensure!(
                    (1..=20).contains(&seconds),
                    "{} must be 1–20 seconds for Cosmos",
                    at("network.block_time")
                );
            }
        }
        cfg.resolve_accounts(at)?;
        Ok(Self {
            #[cfg(feature = "dev")]
            file,
            root,
            cfg,
        })
    }
    #[cfg(feature = "dev")]
    pub fn state(&self) -> PathBuf {
        self.root.join(".chainpit")
    }
    pub fn engine(&self) -> &str {
        CHAINS.iter().find(|c| c.0 == self.cfg.chain).unwrap().1
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn semantic_error_location() {
        let temp = tempfile::tempdir().unwrap();
        let path = temp.path().join("chainpit.toml");
        for (source, expected) in [
            ("[instance]\ntimeout=0", "chainpit.toml:4: instance.timeout"),
            (
                "[instance]\nverify_timeout=121",
                "chainpit.toml:4: instance.verify_timeout",
            ),
            ("network.chain_id=0", "chainpit.toml:3: network.chain_id"),
            (
                "[accounts.player]\nbalance='5 nope'",
                "chainpit.toml:4: accounts.player.balance",
            ),
        ] {
            fs::write(&path, format!("name='demo'\nchain='evm'\n{source}")).unwrap();
            let err = Project::load(path.clone(), false).unwrap_err();
            assert!(err.to_string().contains(expected), "{err}");
        }
    }
    #[test]
    fn heavy_defaults_allow_author_override() {
        let temp = tempfile::tempdir().unwrap();
        let path = temp.path().join("chainpit.toml");
        fs::write(
            &path,
            "name='demo'\nchain='sui'\n[instance]\nmax_instances=2",
        )
        .unwrap();
        let project = Project::load(path.clone(), false).unwrap();
        assert_eq!(project.cfg.instance.max_instances, 2);
        assert_eq!(project.cfg.instance.startup_timeout, 240);
        assert_eq!(
            Project::load(path, true)
                .unwrap()
                .cfg
                .instance
                .max_instances,
            1
        );
    }
    #[test]
    fn units() {
        assert_eq!(amount("0.01 ether").unwrap(), 10u128.pow(16));
        for bad in ["-1", "1 gwei more", "1.22 wei", "1 token"] {
            assert!(amount(bad).is_err());
        }
    }
    #[test]
    fn typo() {
        let e =
            toml::from_str::<Config>("name='a'\nchain='evm'\n[instance]\ntimout=5").unwrap_err();
        assert!(e.span().is_some());
    }
}
