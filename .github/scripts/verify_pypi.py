"""Check the public wheel and sdist before attaching them to a GitHub release."""

import hashlib
import json
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen


def verify(version: str, directory: Path, fetch=urlopen, pause=time.sleep) -> None:
    files = [
        directory / f"chainpit-{version}{ext}"
        for ext in ("-py3-none-any.whl", ".tar.gz")
    ]
    expected = {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in files}
    for _ in range(12):
        try:
            with fetch(
                f"https://pypi.org/pypi/chainpit/{version}/json", timeout=10
            ) as response:
                entries = json.load(response)["urls"]
        except URLError:
            entries = []
        published = {
            f["filename"]: f["digests"]["sha256"] for f in entries if not f["yanked"]
        }
        if published == expected:
            return
        if any(
            published[name] != expected[name]
            for name in published.keys() & expected.keys()
        ):
            raise ValueError("PyPI file differs from the tested distribution")
        pause(10)
    raise TimeoutError(
        "PyPI did not list both expected files within the verification window"
    )


if __name__ == "__main__":
    verify(sys.argv[1], Path("dist"))
    print("PyPI wheel and source archive match the release files")
