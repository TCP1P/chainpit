"""Verify ordered setup against a real offline Surfpool account snapshot."""

import json
import subprocess
import tempfile
from pathlib import Path

from solders.pubkey import Pubkey


def test_project(root: Path):
    project = root / "sample"
    subprocess.run(["chainpit", "new", project, "--chain", "solana"], check=True)
    address = str(Pubkey.new_unique())
    snapshot = project / "snapshot.json"
    account = {
        "lamports": 12345678,
        "owner": "11111111111111111111111111111111",
        "data": "",
        "executable": False,
        "rentEpoch": 0,
    }
    snapshot.write_text(json.dumps({address: account}))
    with (project / "chainpit.toml").open("a") as file:
        file.write(
            '\n[network]\nfixture = "snapshot.json"\n'
            '[challenge]\nbefore_deploy = ["seed.py", "check_seed.py"]\n'
        )
    (project / "seed.py").write_text(
        "import asyncio\n"
        "async def setup(ctx):\n"
        "    ctx.setup_loop = asyncio.get_running_loop()\n"
        f"    value = ctx.rpc('getBalance', ['{address}'])['value']\n"
        "    ctx.publish('seed', str(value))\n"
    )
    (project / "check_seed.py").write_text(
        "def setup(ctx):\n"
        "    assert ctx.state['published']['seed'] == '12345678'\n"
        "    ctx.publish('ready', 'yes')\n"
    )
    original = (project / "deploy.py").read_text()
    (project / "deploy.py").write_text(
        original.replace("def deploy(", "def deploy_program_and_state(") + "\n"
        "import asyncio\n"
        "async def deploy(ctx):\n"
        "    assert ctx.setup_loop is asyncio.get_running_loop()\n"
        "    assert ctx.state['published']['ready'] == 'yes'\n"
        "    return deploy_program_and_state(ctx)\n"
    )
    subprocess.run(["chainpit", "check"], cwd=project, check=True)
    exported = root / "bundle"
    subprocess.run(["chainpit", "build", "--export", exported], cwd=project, check=True)
    for file in ("seed.py", "check_seed.py", "deploy.py", "snapshot.json"):
        assert (exported / file).read_bytes() == (project / file).read_bytes()
    snapshot.write_text(json.dumps({address: None}))
    result = subprocess.run(
        ["chainpit", "config"], cwd=project, capture_output=True, text=True, check=False
    )
    assert result.returncode != 0 and "offline accounts" in result.stderr
    print("Offline snapshot, ordered sync and async setup, reset and export passed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        test_project(Path(directory))
