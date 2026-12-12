import os
import re
import tomllib
from pathlib import Path

cli = tomllib.loads(Path("crates/cli/Cargo.toml").read_text())["package"]["version"]
sdk = tomllib.loads(Path("python/pyproject.toml").read_text())["project"]["version"]
packages = tomllib.loads(Path("Cargo.lock").read_text())["package"]
locked = [p["version"] for p in packages if p["name"] == "chainpit"]
if not re.fullmatch(r"(?:0|[1-9]\d*)(?:\.(?:0|[1-9]\d*)){2}", cli):
    raise SystemExit(f"Expected a stable major.minor.patch version, found {cli}")
tag = os.getenv("GITHUB_REF_NAME") if os.getenv("GITHUB_REF_TYPE") == "tag" else None
if locked != [cli] or cli != sdk or (tag is not None and tag != "v" + cli):
    raise SystemExit(
        f"Release versions differ. CLI {cli}, lockfile {locked}, Python {sdk}, tag {tag}"
    )
