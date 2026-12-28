"""Plan a stable release in a checked-out CI workspace. Never push from Python."""

import re
import subprocess
import sys
import tomllib
from pathlib import Path

MANIFESTS = ("crates/cli/Cargo.toml", "Cargo.lock", "python/pyproject.toml")
SHIPPED = (
    "Cargo.toml",
    "Cargo.lock",
    "rust-toolchain.toml",
    ".dockerignore",
    "crates",
    "docker",
    "python/pyproject.toml",
    "python/src",
    "templates",
    "web",
)
STABLE = re.compile(r"v(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}")


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], text=True).strip()


def prepare(base: str) -> str | None:
    if not re.fullmatch(r"[0-9a-f]{40}", base) or not base.strip("0"):
        raise ValueError("Expected the previous main commit")
    if git("rev-parse", "HEAD") != git("rev-parse", "origin/main"):
        return None
    cli = tomllib.loads(Path(MANIFESTS[0]).read_text(encoding="utf-8"))
    current = cli["package"]["version"]
    if not STABLE.fullmatch("v" + current):
        raise ValueError("Expected a stable CLI version")
    tags = git("tag", "--list", "v*", "--sort=-version:refname").splitlines()
    latest = next((tag for tag in tags if STABLE.fullmatch(tag)), None)
    higher = not latest or tuple(map(int, current.split("."))) > tuple(
        map(int, latest[1:].split("."))
    )
    if not git("diff", "--name-only", base, "HEAD", "--", *SHIPPED):
        # A workflow repair can finish an explicit release that failed CI before tagging.
        repair = git("diff", "--name-only", base, "HEAD", "--", ".github/workflows")
        return "v" + current if latest and higher and repair else None
    if higher:
        return "v" + current
    if latest != "v" + current:
        raise ValueError(f"Version {current} is behind {latest}. Update the manifests.")
    if git("rev-parse", latest + "^{commit}") == git("rev-parse", "HEAD"):
        return None

    prefix, patch = current.rsplit(".", 1)
    version = f"{prefix}.{int(patch) + 1}"
    for name in MANIFESTS:
        path = Path(name)
        data = path.read_text(encoding="utf-8")
        old = f'name = "chainpit"\nversion = "{current}"'
        if data.count(old) != 1:
            raise ValueError(f"Expected one Chainpit version in {name}")
        path.write_text(
            data.replace(old, old.replace(current, version)),
            encoding="utf-8",
            newline="\n",
        )
    return "v" + version


if __name__ == "__main__":
    tag = prepare(sys.argv[1])
    if tag:
        print(f"tag={tag}")
    else:
        print("No new release for this push.", file=sys.stderr)
