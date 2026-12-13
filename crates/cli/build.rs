use sha2::{Digest, Sha256};
use std::{
    collections::BTreeMap,
    fs,
    path::{Path, PathBuf},
};

fn collect(base: &Path, path: &Path, output: &mut BTreeMap<String, PathBuf>) {
    println!("cargo:rerun-if-changed={}", path.display());
    if path.is_file() {
        let name = path
            .strip_prefix(base)
            .unwrap()
            .to_str()
            .unwrap()
            .replace('\\', "/");
        output.insert(name, path.to_owned());
        return;
    }
    for file in fs::read_dir(path).unwrap() {
        let file = file.unwrap();
        let p = file.path();
        if matches!(
            file.file_name().to_str(),
            Some(
                "__pycache__"
                    | "out"
                    | "cache"
                    | "target"
                    | ".pytest_cache"
                    | "build"
                    | "node_modules"
            )
        ) {
            continue;
        }
        collect(base, &p, output);
    }
}

fn files(roots: &[&str]) -> BTreeMap<String, PathBuf> {
    let base = Path::new("../..");
    let mut files = BTreeMap::new();
    for root in roots {
        collect(base, &base.join(root), &mut files);
    }
    files
}

fn main() {
    // Relative names and sorted entries keep the host CLI and Linux image comparable.
    let mut digest = Sha256::new();
    for (name, path) in files(&[
        "Cargo.lock",
        "crates/cli/Cargo.toml",
        "crates/cli/src/main.rs",
        "crates/core",
        "crates/adapters",
        "crates/server",
        "crates/gateway",
        "python/pyproject.toml",
        "python/src/chainpit",
        "web",
    ]) {
        digest.update(name.as_bytes());
        digest.update([0]);
        digest.update(Sha256::digest(fs::read(path).unwrap()));
    }
    println!("cargo:rustc-env=CHAINPIT_SOURCE={:x}", digest.finalize());

    let mut code = String::from("pub const ASSETS:&[(&str,&str)]=&[\n");
    if std::env::var_os("CARGO_FEATURE_DEV").is_some() {
        for (name, path) in files(&["templates", "python/src/chainpit"]) {
            code.push_str(&format!(
                "({name:?},include_str!({:?})),\n",
                path.canonicalize().unwrap()
            ));
        }
    } else {
        let engines = std::env::vars()
            .filter_map(|(key, _)| key.strip_prefix("CARGO_FEATURE_").map(str::to_lowercase))
            .collect::<Vec<_>>();
        assert_eq!(
            engines.len(),
            1,
            "Enable one chain feature or the dev feature"
        );
        println!("cargo:rustc-env=CHAINPIT_CHAIN={}", engines[0]);
    }
    code.push_str("];");
    fs::write(
        Path::new(&std::env::var_os("OUT_DIR").unwrap()).join("assets.rs"),
        code,
    )
    .unwrap();
}
