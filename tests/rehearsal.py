"""Rehearse repeated EVM launches and a restart on a disposable Compose service."""

import os
import secrets
import subprocess
import tempfile
from pathlib import Path

from matrix import read, url
from player import launch, play


def rehearse(root: Path) -> None:
    name = "rehearsal-" + secrets.token_hex(6)
    project = root / name
    image = f"chainpit-evm-{name}:local"
    compose = ["docker", "compose", "-p", name, "-f", project / "compose.yaml"]
    os.environ.update(FLAG=secrets.token_hex(24), PORT="127.0.0.1:")
    subprocess.run(["chainpit", "new", project, "--chain", "evm"], check=True)
    subprocess.run(["chainpit", "build", "--release"], cwd=project, check=True)
    try:
        subprocess.run([*compose, "up", "-d", "--pull", "never"], check=True)
        server = read(*compose, "ps", "-q", "challenge")
        base = url(server)
        for _ in range(3):
            play(base, 5)

        user, _ = launch(base)
        with user:
            subprocess.run([*compose, "restart", "challenge"], check=True)
            base = url(server)
            status = user.get(base + "/api/status", timeout=10)
            status.raise_for_status()
            assert "instance" not in status.json(), "Session survived service restart"
        play(base, 5)
        print("Restart discarded the active instance and restored full capacity.")
    finally:
        subprocess.run([*compose, "down"], check=True)
        subprocess.run(["docker", "image", "rm", image], check=True)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Rehearsal requires Python assertions")
    with tempfile.TemporaryDirectory() as directory:
        rehearse(Path(directory))
