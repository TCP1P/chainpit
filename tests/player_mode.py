"""Exercise a generated sample with the real public player API inside the offline checks image."""

import json
import os
import secrets
import subprocess
import tempfile
from pathlib import Path

from chainpit import Challenge
from lifecycle import BASE, wait_ready

SOLUTION = """from pathlib import Path
import runpy

def solve(ctx):
    assert not hasattr(ctx, "deployer")
    assert not hasattr(ctx, "deploy")
    assert not ctx.is_solved()
    assert ctx.balance() > 0
    if ctx.chain == "evm":
        abi = [{"type": "function", "name": "finish", "inputs": [], "outputs": [],
                "stateMutability": "nonpayable"}]
        ctx.transact(ctx.contract(abi).functions.finish())
    else:
        runpy.run_path(str(Path(SAMPLE) / "tests/test_challenge.py"))["finish"](ctx)
"""


def command(root, *args):
    result = subprocess.run(
        ["chainpit", *args, "--json"],
        check=False,
        cwd=root,
        text=True,
        capture_output=True,
        timeout=600,
    )
    if result.returncode:
        raise RuntimeError(f"{args[0]} failed: {result.stderr[-360:]}")
    assert "/rpc/" not in result.stdout and "cookie" not in result.stdout
    return json.loads(result.stdout)


def exercise(sample, tmp):
    solve = SOLUTION.replace("SAMPLE", repr(str(sample)))
    script = sample / "solve.py"
    with script.open("x") as f:
        f.write(solve)
    try:
        assert command(sample, "test", "--player") == {"solved": True}
    finally:
        script.unlink()
    server = subprocess.Popen(
        ["chainpit", "serve"],
        cwd=sample,
        env={**os.environ, "FLAG": secrets.token_hex(24)},
    )
    try:
        wait_ready(server)
        assert not Challenge(BASE).status()["active"]
        start = command(tmp, "play", BASE, "--dir", "player")
        project = tmp / "player"
        assert command(project, "connect")["address"] == start["address"]
        assert command(project / "tests", "status")["remaining"] > 0
        shell = subprocess.run(
            ["chainpit", "shell"],
            input="print(ctx.chain, player.address, challenge.remaining > 0)\n",
            text=True,
            capture_output=True,
            cwd=project,
            check=True,
            timeout=30,
        )
        assert f"{start['chain']} {start['address']} True" in shell.stdout
        assert command(project, "test") == {"tests": "pass"}
        assert not command(project, "check")["solved"]
        (project / "solve.py").write_text(solve)
        assert command(project, "solve") == {"solved": True}
        assert command(project, "check")["solved"]
        assert command(project, "stop")["stopped"]
        assert not (project / ".chainpit/session.json").exists()
        print(
            start["chain"],
            "public player workspace and reference test passed",
            flush=True,
        )
    finally:
        server.terminate()
        server.wait(timeout=30)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        exercise(Path.cwd(), Path(temp))
