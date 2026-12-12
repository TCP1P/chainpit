"""Exercise failed launches and rollback on a disposable EVM Compose project."""

import json
import os
import secrets
import subprocess
import time
from pathlib import Path

import requests
from compose import read, run
from player import launch, play


def logs(server: str, private: list[str]) -> str:
    output = subprocess.check_output(
        ["docker", "logs", server], text=True, stderr=subprocess.STDOUT
    )
    for value in [os.environ["FLAG"], *private]:
        assert value and value not in output, "Private value in launcher log"
    return output


def check_exit(base: str, server: str) -> None:
    user, info = launch(base)
    with user:
        cookie = next(c for c in user.cookies if c.name == "chainpit")
        assert cookie.secure, "Enable CHAINPIT_HTTPS for this rehearsal"
        # Only the disposable service's sole Anvil process is in scope.
        run(
            "docker",
            "exec",
            server,
            "python",
            "-c",
            """
import os, signal
from pathlib import Path
nodes = [p.parent for p in Path('/proc').glob('[0-9]*/comm')
         if p.read_text().strip() == 'anvil']
assert len(nodes) == 1
os.kill(int(nodes[0].name), signal.SIGTERM)
""",
        )
        for _ in range(40):
            status = user.get(base + "/api/status", timeout=3)
            status.raise_for_status()
            if "instance" not in status.json():
                break
            time.sleep(0.25)
        else:
            raise AssertionError("Service retained a stopped simulator")
        recorded = logs(server, [cookie.value, info["player"]["key"], info["rpc"]])
        assert "Simulator exited before expiry" in recorded
    play(base, 5)
    print("Simulator exit detected. All five slots recovered.")


def rollback(root: Path, compose: list, base: str, server: str) -> None:
    """Run a broken setup hook, restore the exact image and exercise fresh sessions."""
    original = read("docker", "inspect", "-f", "{{.Image}}", server)
    canary = secrets.token_hex(16)
    hook = root / "broken.py"
    hook.write_text(f"def deploy(ctx):\n    raise RuntimeError('{canary}')\n")
    override = root / "failure.json"
    override.write_text(
        json.dumps(
            {
                "services": {
                    "challenge": {
                        "volumes": [f"{hook.resolve()}:/challenge/deploy.py:ro"]
                    }
                }
            }
        )
    )

    def up(*extra):
        run(
            *compose,
            *extra,
            "up",
            "-d",
            "--pull",
            "never",
            "--wait",
            "--wait-timeout",
            "60",
        )
        return read(*compose, "ps", "-q", "challenge")

    failed = up("-f", override)
    assert failed != server
    try:
        try:
            launch(base)
        except requests.HTTPError as exc:
            assert exc.response.status_code == 503 and canary not in exc.response.text
        else:
            raise AssertionError("Broken deployment became playable")
        recorded = logs(failed, [canary])
        assert "Instance setup failed" in recorded and "deploying" in recorded
    finally:
        restored = up()
    assert restored != failed
    assert read("docker", "inspect", "-f", "{{.Image}}", restored) == original
    play(base, 5)
    print("Deployment failure recorded without hook details. Rollback passed.")
