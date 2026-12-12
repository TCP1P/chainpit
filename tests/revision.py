"""Identify the exact launcher, SDK, templates, image recipes and integration tests."""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

from measurements import validate

INPUTS = (
    ".dockerignore",
    "Cargo.toml",
    "Cargo.lock",
    "rust-toolchain.toml",
    "crates",
    "docker",
    "python",
    "templates",
    "tests",
    "web",
)


def snapshot(destination: Path) -> str:
    """Copy Git-visible build inputs once, including a checkout's uncommitted work."""
    paths = subprocess.check_output(
        ["git", "ls-files", "-co", "--exclude-standard", "-z", "--", *INPUTS]
    )
    manifest = {}
    for name in sorted(paths.decode().split("\0")):
        if not name:
            continue
        source = Path(name)
        if source.is_symlink():
            raise ValueError(f"Expected a regular source file: {name}")
        data = source.read_bytes()
        manifest[name] = hashlib.sha256(data).hexdigest()
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    content = json.dumps(manifest, sort_keys=True, indent=2).encode()
    (destination / "inputs.json").write_bytes(content)
    return hashlib.sha256(content).hexdigest()


def validate_report(report: dict) -> None:
    if not report.get("benchmarked") or not report.get("verified"):
        raise ValueError("Missing integration or benchmark results")
    data = report["measurements"]
    if data["chain"] != report["chain"] or data["image_bytes"] != report["image_bytes"]:
        raise ValueError("Measurements differ from the tested challenge")
    validate(data)


def validate_image(image_id: str, report: dict, chain: str, commit: str) -> None:
    if not commit or report["commit"] != commit or report["chain"] != chain:
        raise ValueError("This runtime was tested for a different revision or chain")
    if not image_id.startswith("sha256:") or report["runtime_id"] != image_id:
        raise ValueError("Runtime image ID differs from the tested image")
    validate_report(report)


def collect(reports: list[dict]) -> dict:
    chains = {
        p.name for p in Path("templates").iterdir() if p.is_dir() and p.name != "common"
    }
    if len(reports) != len(chains) or {r["chain"] for r in reports} != chains:
        raise ValueError("Expected one result per adapter")
    revisions = {(r["source_sha256"], r["commit"]) for r in reports}
    if len(revisions) != 1:
        raise ValueError("Cannot combine results from different revisions")
    for report in reports:
        validate_report(report)
    digest, commit = revisions.pop()
    return {
        "source_sha256": digest,
        "commit": commit,
        "adapters": sorted(reports, key=lambda r: r["chain"]),
    }


def validate_release(release: dict, report: dict, commit: str) -> None:
    """Bind a downloaded artifact to the report attached to its GitHub release."""
    if release["commit"] != commit or report["commit"] != commit:
        raise ValueError("Release and runtime must match the tag push")
    if report not in release["adapters"]:
        raise ValueError("Runtime report differs from the published release")


def restore(directory: Path, chain: str, tag: str, commit: str | None = None) -> None:
    """Tag the exact runtime tested by the integration job."""
    report = json.loads((directory / "report.json").read_text())
    if commit is not None:
        release = json.loads((directory / "verification.json").read_text())
        validate_release(release, report, commit)
    else:
        commit = os.environ["GITHUB_SHA"]
    subprocess.run(
        ["docker", "image", "load", "-i", directory / "runtime.tar"], check=True
    )
    image_id = subprocess.check_output(
        ["docker", "image", "inspect", "-f", "{{.Id}}", report["runtime_tag"]],
        text=True,
    ).strip()
    validate_image(image_id, report, chain, commit)
    subprocess.run(["docker", "tag", image_id, tag], check=True)


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Revision checks require Python assertions")
    if sys.argv[1] == "restore":
        restore(Path(sys.argv[2]), sys.argv[3], sys.argv[4], *sys.argv[5:])
    elif sys.argv[1] == "collect":
        print(
            json.dumps(
                collect([json.loads(Path(f).read_text()) for f in sys.argv[2:]]),
                indent=2,
            )
        )
    else:
        sys.exit("Use collect or restore")
