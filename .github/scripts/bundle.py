"""Verify the complete versioned download set before any publishing job."""

import hashlib
import sys
import tomllib
from pathlib import Path

from platform_wheel import TAGS


def python_files(version: str) -> set[str]:
    prefix = f"chainpit-{version}"
    return {f"{prefix}.tar.gz"} | {
        f"{prefix}-py3-none-{tag}.whl" for tag in ("any", *TAGS.values())
    }


def bundle(directory: Path, version: str) -> None:
    expected = (
        python_files(version)
        | {"chainpit-ton.tar.gz"}
        | {f"chainpit-{version}-{platform}.tar.gz" for platform in TAGS}
    )
    files = {p.name for p in directory.iterdir()} - {"SHA256SUMS"}
    if expected != files:
        raise ValueError(
            f"Missing downloads {sorted(expected - files)}, unexpected downloads {sorted(files - expected)}"
        )
    lines = []
    for name in sorted(files):
        path = directory / name
        if not path.is_file() or not path.stat().st_size:
            raise ValueError(f"Expected a nonempty archive at {path}")
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        lines.append(f"{digest}  {name}\n")
    (directory / "SHA256SUMS").write_text(
        "".join(lines), encoding="ascii", newline="\n"
    )


if __name__ == "__main__":
    project = tomllib.loads(Path("python/pyproject.toml").read_text(encoding="utf-8"))
    bundle(Path(sys.argv[1]), project["project"]["version"])
