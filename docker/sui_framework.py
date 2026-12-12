"""Populate Move's cache for offline builds in the Sui checks image."""

import hashlib
import shutil
import tarfile
from pathlib import Path
from urllib.request import urlretrieve

tag = "mainnet-v1.58.3"
archive = Path("sui.tar.gz")
urlretrieve(
    f"https://codeload.github.com/MystenLabs/sui/tar.gz/refs/tags/{tag}", archive
)
digest = "af532827aa7280fa076f1b03e9584f55c74aa611979f0c374edc62525881a1ac"
with archive.open("rb") as stream:
    if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
        raise ValueError("Sui framework checksum mismatch")

dest = Path.home() / ".move" / f"https___github_com_MystenLabs_sui_git_{tag}"
with tarfile.open(archive) as tar:
    for member in tar:
        if not member.isfile():
            continue
        path = Path(member.name).relative_to(f"sui-{tag}")
        if path.parts[:3] != ("crates", "sui-framework", "packages"):
            continue
        if path.parts[3] not in ("move-stdlib", "sui-framework") or ".." in path.parts:
            continue
        (dest / path).parent.mkdir(parents=True, exist_ok=True)
        with (dest / path).open("wb") as output:
            shutil.copyfileobj(tar.extractfile(member), output)
