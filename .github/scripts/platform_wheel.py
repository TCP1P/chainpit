"""Ship the tested standalone CLI in the wheel's standard scripts directory."""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TAGS = {
    "linux-x64": "manylinux_2_17_x86_64",
    "windows-x64": "win_amd64",
    "macos-arm64": "macosx_11_0_arm64",
}


def build(binary: Path, platform: str, dist: Path) -> None:
    tag = TAGS[platform]
    (source,) = dist.glob("chainpit-*-py3-none-any.whl")
    prefix = source.name.removesuffix("-py3-none-any.whl")
    version = subprocess.check_output([binary, "--version"], text=True).strip()
    if version != prefix.replace("-", " ") or binary.name != (
        "chainpit.exe" if platform == "windows-x64" else "chainpit"
    ):
        raise ValueError("The CLI must match the SDK version and platform")
    wheel = [sys.executable, "-m", "wheel"]
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([*wheel, "unpack", source, "-d", tmp], check=True)
        root = Path(tmp) / prefix
        scripts = root / f"{prefix}.data" / "scripts"
        scripts.mkdir(parents=True)
        shutil.copy2(binary, scripts / binary.name)
        metadata = root / f"{prefix}.dist-info" / "WHEEL"
        data = metadata.read_text(encoding="utf-8")
        if "Tag: py3-none-any" not in data or "Root-Is-Purelib: true" not in data:
            raise ValueError("Expected a pure Python SDK wheel")
        metadata.write_text(
            data.replace("Tag: py3-none-any", f"Tag: py3-none-{tag}").replace(
                "Root-Is-Purelib: true", "Root-Is-Purelib: false"
            ),
            encoding="utf-8",
            newline="\n",
        )
        subprocess.run([*wheel, "pack", root, "-d", dist], check=True)


if __name__ == "__main__":
    build(Path(sys.argv[1]).resolve(), sys.argv[2], Path(sys.argv[3]))
