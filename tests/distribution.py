"""Install a local wheel into a clean environment and exercise the matching CLI."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


def check(binary: Path, dist: Path, root: Path, native: bool = False) -> None:
    subprocess.run([sys.executable, "-m", "venv", root / "env"], check=True)
    python = root / "env" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    subprocess.run(
        [
            python,
            "-m",
            "pip",
            "install",
            "--no-index",
            "--find-links",
            dist,
            "chainpit",
        ],
        check=True,
    )
    if native:
        installed = python.parent / binary.name
        assert installed.read_bytes() == binary.read_bytes(), "CLI differs from archive"
        binary = installed
    sdk = subprocess.check_output(
        [
            python,
            "-I",
            "-c",
            "from chainpit import Challenge, Player; from importlib.metadata import version; print(version('chainpit'))",
        ],
        cwd=root,
        text=True,
    ).strip()

    def run(*args, cwd=root, stdin=None):
        return subprocess.check_output(
            [binary, *args],
            cwd=cwd,
            text=True,
            input=stdin,
            env=dict(os.environ, CHAINPIT_PYTHON=str(python)),
        )

    assert run("--version").strip() == f"chainpit {sdk}"
    chains = json.loads(run("chains", "--json"))
    assert len(chains) == 10
    for entry in chains:
        name = entry["chain"]
        project = root / name
        run("new", name, "--chain", name)
        assert (project / "compose.yaml").is_file()
        assert (project / "tests/test_challenge.py").is_file()
        config = json.loads(run("config", "--json", cwd=project / "tests"))
        assert config["chain"] == name and config["name"] == name
        assert config["objective"]
        player = f"play-{name}"
        result = json.loads(run("play", "--dir", player, "--chain", name, "--json"))
        assert result["chain"] == name and (root / player / "solve.py").is_file()
    # A base install should be able to inspect a session without Web3.py.
    connection = root / "connection.json"
    connection.write_text(
        json.dumps(
            {
                "CHAIN": "evm",
                "RPC_URL": "https://example.invalid",
                "PLAYER_ADDRESS": "sample-player",
                "TARGET": "practice",
            }
        )
    )
    run("connect", "--from-json", connection, cwd=root / "play-evm")
    assert "sample-player" in run(
        "shell", cwd=root / "play-evm", stdin="print(player.address)\n"
    )
    print(f"Installed SDK {sdk}, matching binary and {len(chains)} templates passed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        check(
            Path(sys.argv[1]).resolve(),
            Path(sys.argv[2]).resolve(),
            Path(directory),
            "--native" in sys.argv[3:],
        )
