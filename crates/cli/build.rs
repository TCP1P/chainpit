use std::{fs, path::Path};
fn collect(base: &Path, path: &Path, output: &mut String) {
    println!("cargo:rerun-if-changed={}", path.display());
    for file in fs::read_dir(path).unwrap().flatten() {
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
        if p.is_dir() {
            collect(base, &p, output);
            continue;
        }
        let name = p
            .strip_prefix(base)
            .unwrap()
            .to_string_lossy()
            .replace('\\', "/");
        output.push_str(&format!(
            "({name:?},include_str!({:?})),\n",
            p.canonicalize().unwrap()
        ));
    }
}
fn main() {
    let mut code = String::from("pub const ASSETS:&[(&str,&str)]=&[\n");
    if std::env::var_os("CARGO_FEATURE_DEV").is_some() {
        for dir in ["templates", "python/src/chainpit"] {
            let base = Path::new("../..");
            collect(base, &base.join(dir), &mut code);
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
