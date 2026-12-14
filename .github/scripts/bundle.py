"""Verify the complete versioned download set before any publishing job."""

import hashlib
import sys
import tomllib
from pathlib import Path

from platform_wheel import TAGS

MARKERS = {
    "linux-x64": 'sys_platform == "linux" and platform_machine == "x86_64"',
    "macos-arm64": 'sys_platform == "darwin" and platform_machine == "arm64"',
    "windows-x64": 'sys_platform == "win32" and (platform_machine == "AMD64" or platform_machine == "x86_64")',
}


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
    files = {p.name for p in directory.iterdir()} - {"SHA256SUMS", "evm.txt"}
    if expected != files:
        raise ValueError(
            f"Missing downloads {sorted(expected - files)}, unexpected downloads {sorted(files - expected)}"
        )
    digests = {}
    for name in sorted(files):
        path = directory / name
        if not path.is_file() or not path.stat().st_size:
            raise ValueError(f"Expected a nonempty archive at {path}")
        with path.open("rb") as stream:
            digests[name] = hashlib.file_digest(stream, "sha256").hexdigest()
    url = f"https://github.com/TCP1P/chainpit/releases/download/v{version}"
    installer = []
    for platform, tag in TAGS.items():
        wheel = f"chainpit-{version}-py3-none-{tag}.whl"
        installer.append(
            f"chainpit[evm,test] @ {url}/{wheel}#sha256={digests[wheel]} ; {MARKERS[platform]}\n"
        )
    data = "".join(installer).encode("ascii")
    (directory / "evm.txt").write_bytes(data)
    digests["evm.txt"] = hashlib.sha256(data).hexdigest()
    (directory / "SHA256SUMS").write_text(
        "".join(f"{digest}  {name}\n" for name, digest in digests.items()),
        encoding="ascii",
        newline="\n",
    )


if __name__ == "__main__":
    project = tomllib.loads(Path("python/pyproject.toml").read_text(encoding="utf-8"))
    bundle(Path(sys.argv[1]), project["project"]["version"])
