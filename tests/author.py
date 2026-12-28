"""Portable CLI acceptance tests. Each test owns an isolated project directory."""

import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path
from urllib.request import Request, urlopen

import pytest
from revision import collect, validate_image, validate_release
from traffic import percentile, perform, workload

cli = os.getenv("CHAINPIT_BIN", "chainpit")


def test_rehearsal_workload(tmp_path):
    path = tmp_path / "workload.py"
    path.write_text("def probe(rpc, instance): return False\n")
    with pytest.raises(SystemExit, match="Define complete"):
        workload(path)
    with path.open("a") as file:
        file.write("def complete(rpc, instance): raise ValueError(rpc)\n")
    probe, complete = workload(path)
    info = {"rpc": "/private-path"}
    with pytest.raises(ValueError, match="return None"):
        perform(probe, "https://localhost", info)
    with pytest.raises(RuntimeError, match="complete failed") as exc:
        perform(complete, "https://localhost", info)
    assert "private-path" not in str(exc.value)
    assert percentile(Counter({3: 18, 21: 1, 4000: 1})) == 2.1


def test_revision_gate():
    profile = json.loads(Path("docs/benchmarks.json").read_text())
    reports = [
        {
            "source_sha256": "a" * 64,
            "commit": "b" * 40,
            "runtime_id": "sha256:" + "c" * 64,
            "verified": True,
            "benchmarked": True,
            "measurements": sample,
            "chain": sample["chain"],
            "image_bytes": sample["image_bytes"],
        }
        for sample in profile["runs"]
    ]
    release = collect(reports)
    assert len(release["adapters"]) == 10
    first = reports[0]
    validate_release(release, first, first["commit"])
    with pytest.raises(ValueError, match="tag push"):
        validate_release(release, first, "different")
    with pytest.raises(ValueError, match="published release"):
        validate_release(release, dict(first, runtime_id="changed"), first["commit"])
    args = (first["runtime_id"], first, first["chain"], first["commit"])
    validate_image(*args)
    with pytest.raises(ValueError, match="image ID"):
        validate_image("sha256:" + "d" * 64, *args[1:])
    with pytest.raises(ValueError, match="revision or chain"):
        validate_image(*args[:3], "different")
    with pytest.raises(ValueError, match="one result"):
        collect(reports[:-1])
    with pytest.raises(ValueError, match="one result"):
        collect([first, *reports[:-1]])
    with pytest.raises(ValueError, match="different revisions"):
        collect([dict(first, source_sha256="changed"), *reports[1:]])
    with pytest.raises(ValueError, match="Missing"):
        collect([dict(first, benchmarked=False), *reports[1:]])


def test_player_control_ids():
    web = Path(__file__).resolve().parents[1] / "web"
    html = (web / "index.html").read_text(encoding="utf-8")
    ids = re.findall(r'\bid="([^"]+)"', html)
    assert len(ids) == len(set(ids)), "An icon or field shadows another element"
    for control in ["start", "verify", "restart", "stop", "probe"]:
        assert re.search(rf'<button [^>]*id="{control}"', html)


def test_machine_output(tmp_path):
    failure = run(tmp_path, "--json", "check", "--typo", success=False)
    assert "--typo" in json.loads(failure)["error"]
    assert "\x1b" not in failure
    assert run(tmp_path, "chains", "--quiet") == ""
    assert len(json.loads(run(tmp_path, "chains", "--json", "--no-color"))) == 10


def test_manual_player_workspace(tmp_path, monkeypatch):
    run(tmp_path, "play", "--dir", "client", "--chain", "near")
    root = tmp_path / "client"
    script = root / "solve.py"
    script.write_text(
        "async def solve(ctx):\n    assert ctx.player.address == 'guest'\n"
    )
    assert "exists" in run(tmp_path, "play", "--dir", "client", success=False)
    assert script.read_text().startswith("async def solve")
    assert "connect" in run(root, "solve", success=False)
    data = {
        "CHAIN": "near",
        "PLAYER_ADDRESS": "guest",
        "PLAYER_KEY": "not-a-wallet",
        "TARGET": "practice",
        "RPC_URL": "https://example.invalid",
    }
    bundle = tmp_path / "private.json"
    bundle.write_text(json.dumps(data))
    assert "guest" in run(root, "connect", "--from-json", str(bundle))
    session = root / ".chainpit/session.json"
    assert data["PLAYER_KEY"] not in session.read_text()
    assert "browser" in run(root, "check", success=False)
    shell = run(root, "shell", stdin="print(player.address, client is ctx.client)\n")
    assert "guest True" in shell
    assert json.loads(run(root, "solve", "--json"))["manual"]
    assert "guest" in run(tmp_path, "connect", "--config", str(root / "chainpit.toml"))
    bundle.write_text(json.dumps({**data, "CHAIN": "solana"}))
    assert "chain changed" in run(root, "solve", success=False)
    assert "differs" in run(root, "connect", success=False)
    for key, value in data.items():
        monkeypatch.setenv(key, value)
    run(root, "connect", "--env")
    assert "guest" in run(root / "tests", "status")
    script.write_text("def solve(ctx):\n    raise ValueError(ctx.player.key)\n")
    error = run(root, "solve", success=False)
    assert "solve.py:2" in error and data["PLAYER_KEY"] not in error
    run(root, "stop")
    assert not session.exists()


def test_before_project(tmp_path):
    def inspect(*args):
        return json.loads(run(tmp_path, *args, "--json"))

    assert inspect("config", "--default")["chain"] == "evm"
    assert {"forge", "anvil", "python", "docker"} <= inspect("doctor").keys()
    for row in inspect("chains"):
        chain = row["chain"]
        defaults = inspect("config", "--default", "--chain", chain)
        assert defaults["chain"] == chain
        assert defaults["instance"]["max_instances"] == (
            1 if chain in {"sui", "aptos"} else 5
        )
        assert "player" in defaults["accounts"]
        tools = inspect("doctor", "--chain", chain)
        assert row["engine"] in tools
        if chain == "starknet":
            assert "scarb" in tools
        if chain in {"solana", "cosmos", "near", "polkadot"}:
            assert "cargo" in tools
    assert not list(tmp_path.iterdir())
    for args in (
        ("config", "--chain", "sui"),
        ("config", "--default", "--schema"),
        ("config", "--default", "--chain", "unknown"),
        ("config", "--default", "--config", "missing.toml"),
        ("doctor", "--config", "missing.toml"),
        ("doctor", "--chain", "sui", "--config", "missing.toml"),
        ("check",),
    ):
        assert json.loads(run(tmp_path, *args, "--json", success=False))["error"]
    (tmp_path / "chainpit.toml").write_text("chain = ")
    assert "chainpit.toml" in run(tmp_path, "doctor", success=False)
    assert "anvil" in inspect("doctor", "--chain", "evm")


def test_cli_discovery_and_global_flags(tmp_path):
    run(tmp_path, "new", "practice", "--quiet")
    root = tmp_path / "practice"
    with (root / "chainpit.toml").open("a") as file:
        file.write("\n[instance]\ntimeout = 600\n")
    nested = root / "src"
    flags = ["--json", "--no-color"]
    resolved = json.loads(run(nested, *flags, "config"))
    assert resolved["instance"]["timeout"] == 600
    defaults = json.loads(run(nested, "config", "--default", *flags))
    assert defaults["instance"]["timeout"] == 1800
    override = ["--config", str(root / "chainpit.toml")]
    assert json.loads(run(tmp_path, *override, "config", *flags)) == resolved
    doctor = json.loads(run(tmp_path, "doctor", *override, *flags, "--verbose"))
    assert set(doctor) >= {"anvil", "forge", "docker", "python"}
    assert run(nested, "config", "--quiet") == ""
    for command in [
        "new",
        "init",
        "run",
        "check",
        "test",
        "debug",
        "shell",
        "logs",
        "status",
        "reset",
        "stop",
        "config",
        "build",
        "doctor",
        "bench",
        "chains",
    ]:
        help_text = run(tmp_path, command, "--help", "--no-color")
        assert "\x1b" not in help_text
        for flag in (
            "--help",
            "--verbose",
            "--quiet",
            "--json",
            "--config",
            "--no-color",
        ):
            assert flag in help_text


def test_editor_schema(tmp_path):
    from jsonschema import Draft202012Validator

    run(tmp_path, "new", "hello")
    project = tmp_path / "hello"
    schema = json.loads(run(project, "config", "--schema"))
    assert schema == json.loads((project / ".chainpit.schema.json").read_text())
    validator = Draft202012Validator(schema)
    minimal = {"name": "Hello", "chain": "solana"}
    assert validator.is_valid(minimal)
    assert validator.is_valid(
        minimal | {"settings": {"locks": [1, 2], "pool": {"rate": 4}}}
    )
    for invalid in [
        {"name": " "},
        {"chain": "unknown"},
        {"instance": {"timeout": 0}},
        {"instance": {"verify_timeout": 121}},
        {"instance": {"max_instances": 1025}},
        {"network": {"block_time": 0}},
        {"accounts": {"player": {"balance": "missing"}}},
        {"settings": "invalid"},
    ]:
        assert not validator.is_valid(minimal | invalid)


def run(cwd, *args, success=True, stdin=None):
    result = subprocess.run(
        [cli, *args],
        cwd=cwd,
        text=True,
        input=stdin,
        capture_output=True,
        timeout=180,
        check=False,
    )
    assert (result.returncode == 0) == success, result.stderr + result.stdout
    return result.stdout if success else result.stderr


@pytest.mark.parametrize(
    "chain",
    [
        "evm",
        "solana",
        "starknet",
        "bitcoin",
        "aptos",
        "sui",
        "cosmos",
        "near",
        "polkadot",
        "ton",
    ],
)
def test_generate(tmp_path, chain):
    from jsonschema import validate

    run(tmp_path, "new", "hello", "--chain", chain)
    project = tmp_path / "hello"
    schema = json.loads((project / ".chainpit.schema.json").read_text())
    config = json.loads(run(project / "tests", "config", "--json"))
    validate(config, schema)
    assert config["chain"] == chain
    assert config["objective"]
    manifest = project / "chainpit.toml"
    balance = config["accounts"]["player"]["balance"]
    example = f'# [accounts.player]\n# balance = "{balance}"'
    source = manifest.read_text()
    assert example in source
    manifest.write_text(source.replace(example, example.replace("# ", "")))
    assert json.loads(run(project, "config", "--json")) == config
    assert "exists" in run(tmp_path, "new", "hello", success=False)


@pytest.mark.parametrize(
    "chain,manifest,body",
    [
        ("evm", "foundry.toml", "[profile.default]"),
        ("solana", "Anchor.toml", "[programs.localnet]"),
        ("starknet", "Scarb.toml", "[package]"),
        ("bitcoin", "bitcoin.conf", "regtest=1"),
        ("aptos", "Move.toml", "[dependencies.AptosFramework]"),
        ("sui", "Move.toml", "[dependencies.Sui]"),
        ("cosmos", "Cargo.toml", "[dependencies.cosmwasm-std]"),
        ("near", "Cargo.toml", "[dependencies.near-sdk]"),
        ("polkadot", "Cargo.toml", "[dependencies.pallet-revive]"),
        ("ton", "tact.config.json", "{}"),
    ],
)
def test_init(tmp_path, chain, manifest, body):
    (tmp_path / manifest).write_text(body)
    (tmp_path / "deploy.py").write_text("# original")
    preview = json.loads(run(tmp_path, "init", "--dry-run", "--json"))
    assert preview["chain"] == chain
    assert set(preview["planned"]) >= {"chainpit.toml", "compose.yaml"}
    assert {p.name for p in tmp_path.iterdir()} == {manifest, "deploy.py"}
    assert (
        json.loads(run(tmp_path, "init", "--yes", "--json"))["created"]
        == preview["planned"]
    )
    run(tmp_path, "init", "--yes")
    assert (tmp_path / "deploy.py").read_text() == "# original"
    assert (tmp_path / manifest).read_text() == body
    config = json.loads(run(tmp_path, "config", "--json"))
    assert config["objective"] is None
    assert config["chain"] == chain
    cfg = tmp_path / "chainpit.toml"
    cfg.write_text(cfg.read_text() + "\n[instance]\ntimout=10")
    assert "Did you mean timeout" in run(tmp_path, "config", success=False)


def test_init_from_existing_config(tmp_path):
    source = 'name = "Nonstandard layout"\nchain = "near"\n'
    (tmp_path / "chainpit.toml").write_text(source)
    assert "Would add" in run(tmp_path, "init", "--dry-run")
    assert "already selects near" in run(
        tmp_path, "init", "--chain", "evm", "--yes", success=False
    )
    assert not (tmp_path / "compose.yaml").exists()
    run(tmp_path, "init", "--yes")
    assert "chainpit-near-" in (tmp_path / "compose.yaml").read_text()
    assert (tmp_path / "chainpit.toml").read_text() == source
    assert not json.loads(run(tmp_path, "init", "--dry-run", "--json"))["planned"]


def test_settings_round_trip(tmp_path):
    path = tmp_path / "chainpit.toml"
    path.write_text(
        'name="Custom"\nchain="bitcoin"\n[settings]\n'
        'schedule = [{start=2026-12-12, amount="20 sats", multiplier=1.25}]\n'
    )
    expected = {
        "schedule": [{"start": "2026-12-12", "amount": "20 sats", "multiplier": 1.25}]
    }
    assert "settings" not in json.loads(run(tmp_path, "config", "--default", "--json"))
    assert json.loads(run(tmp_path, "config", "--json"))["settings"] == expected
    path.write_text(run(tmp_path, "config"))
    assert json.loads(run(tmp_path, "config", "--json"))["settings"] == expected
    path.write_text(path.read_text().replace("1.25", "inf"))
    assert "settings.schedule" in run(tmp_path, "config", success=False)


@pytest.mark.skipif(not shutil.which("forge"), reason="requires Foundry")
def test_debug_revert_and_reset(tmp_path):
    run(tmp_path, "new", "custom")
    root = tmp_path / "custom"
    cfg = root / "chainpit.toml"
    with cfg.open("a") as file:
        file.write(
            "\n[settings.pool]\namounts = [7, 11]\nenabled = true\n"
            '\n[challenge]\nbefore_deploy = ["first.py"]\n'
        )
    (root / "first.py").write_text(
        "async def setup(ctx):\n"
        "    from web3 import Web3\n"
        "    assert ctx.native(Web3) is ctx.client\n"
        "    assert ctx.settings['pool']['enabled']\n"
        "    ctx.deploy('Challenge')\n"
    )
    (root / "src/Setup.sol").write_text(
        "pragma solidity ^0.8.24;\n"
        "contract Setup {\n"
        "  error TooSmall(uint256 received, uint256 required);\n"
        "  constructor(uint256 amount) { if (amount < 10) revert TooSmall(amount, 10); }\n"
        "  function isSolved() external pure returns (bool) { return false; }\n"
        "}\n"
    )
    script = root / "deploy.py"
    failure = run(root, "check", success=False)
    assert "Setup(uint256 amount) expects 1" in failure and "deploy.py" in failure
    script.write_text(
        "def deploy(ctx):\n    return ctx.deploy('Setup', ctx.settings['pool']['amounts'][0])\n"
    )
    server = subprocess.Popen(
        [cli, "debug", "--port", "0"],
        cwd=root,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        control = root / ".chainpit/control.json"
        for _ in range(240):
            if control.exists():
                break
            assert server.poll() is None, run(root, "logs")
            time.sleep(0.25)
        assert control.exists()
        logs = run(root, "logs")
        assert "ContractCustomError" in logs
        assert "TooSmall(received=7, required=10)" in logs
        assert len(json.loads(run(root, "logs", "--receipts", "--json"))) == 1
        assert "[7, 11]" in run(
            root, "shell", stdin="print(ctx.settings['pool']['amounts'])\n"
        )
        script.write_text(script.read_text().replace("[0]", "[1]"))
        fresh = json.loads(run(root, "reset", "--json"))
        assert fresh["target"] and "settings" not in fresh
        assert len(json.loads(run(root, "logs", "--receipts", "--json"))) == 2
    finally:
        if server.poll() is None:
            if control.exists():
                run(root, "stop")
            else:
                server.terminate()
            server.wait(timeout=15)


@pytest.mark.skipif(not shutil.which("forge"), reason="requires Foundry")
def test_evm_snapshot_isolation(tmp_path):
    run(tmp_path, "new", "snapshots")
    project = tmp_path / "snapshots"
    (project / "tests/test_challenge.py").write_text(
        "import pytest\n"
        "identities = set()\n"
        "@pytest.mark.parametrize('iteration', range(3))\n"
        "def test_restore(challenge, iteration):\n"
        "    identities.add(challenge.player.address)\n"
        "    assert len(identities) == 1\n"
        "    assert not challenge.is_solved()\n"
        "    assert not challenge.state['published']\n"
        "    challenge.publish('iteration', str(iteration))\n"
        "    challenge.transact(challenge.contract('Setup').functions.finish())\n"
        "    assert challenge.is_solved()\n"
    )
    run(project, "test")


@pytest.mark.skipif(not shutil.which("forge"), reason="requires Foundry")
def test_author_build_and_verifier(tmp_path):
    run(tmp_path, "new", "custom")
    root = tmp_path / "custom"
    with (root / "chainpit.toml").open("a") as config:
        config.write(
            f'\n[challenge]\nbuild = [{json.dumps(sys.executable)}, "build.py"]\n'
            'artifacts = ["contract.txt"]\nverify = "verify.py"\n'
        )
    (root / "build.py").write_text(
        "from pathlib import Path\nPath('contract.txt').write_text('Setup')\n"
    )
    verifier = root / "verify.py"
    verifier.write_text(
        "from pathlib import Path\n"
        "async def verify(ctx):\n"
        "    name = Path('contract.txt').read_text()\n"
        "    return ctx.contract(name).functions.complete().call()\n"
    )
    (root / "tests/test_async.py").write_text(
        "import asyncio\n"
        "def test_async_completion(challenge):\n"
        "    async def check():\n"
        "        assert not await challenge.is_solved_async()\n"
        "        challenge.transact(challenge.contract('Setup').functions.finish())\n"
        "        assert await challenge.is_solved_async()\n"
        "    asyncio.run(check())\n"
    )
    run(root, "test", "-k", "completion")
    verifier.write_text("def verify(ctx):\n    return 'true'\n")
    assert "must return a boolean" in run(root, "check", success=False)
    verifier.write_text("def verify(ctx):\n    return True\n")
    assert "already solved" in run(root, "check", success=False)
    with (root / "chainpit.toml").open("a") as config:
        config.write("\n[instance]\nverify_timeout = 1\n")
    verifier.write_text(
        "def verify(ctx):\n    import time\n    time.sleep(5)\n    return True\n"
    )
    failure = run(root, "check", success=False)
    assert "exceeded 1s" in failure and "instance.verify_timeout" in failure
    (root / "build.py").write_text("raise SystemExit('build failed')")
    assert "build failed" in run(root, "check", success=False)


@pytest.mark.skipif(not shutil.which("forge"), reason="requires Foundry")
def test_custom_setup_and_direct_pytest(tmp_path):
    run(tmp_path, "new", "custom")
    project = tmp_path / "custom"
    with (project / "chainpit.toml").open("a") as config:
        config.write('\n[accounts.player]\nbalance = "1.5 ether"\n')
    (project / "deploy.py").write_text(
        "async def deploy(ctx):\n"
        "    alice = ctx.account('alice', balance='2 ether')\n"
        "    ctx.publish('Alice', alice.address)\n"
        "    ctx.deploy('Challenge', alias='practice')\n"
        "    return ctx.deploy('Setup')\n"
    )
    with (project / "tests/test_challenge.py").open("a") as test:
        test.write(
            "\n\ndef test_custom_setup(challenge):\n"
            "    assert challenge.balance('alice') == challenge.ether(2)\n"
            "    assert challenge.state['published']['Alice'] == challenge.account('alice').address\n"
            "    assert challenge.contract('practice').address != challenge.state['target']\n"
        )
    subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-k", "custom_setup or player_balance"],
        cwd=project,
        timeout=180,
        check=True,
    )


@pytest.mark.skipif(not shutil.which("forge"), reason="requires Foundry")
def test_watch_invalid_config(tmp_path):
    run(tmp_path, "new", "edit")
    root = tmp_path / "edit"
    config = root / "chainpit.toml"
    original = config.read_text()
    nested = root / "src"
    server = subprocess.Popen(
        [cli, "run", "--watch", "--port", "0", "--json"],
        cwd=root,
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        assert (
            server.stdout and json.loads(server.stdout.readline())["status"] == "ready"
        )
        before = json.loads(run(nested, "status", "--json"))["instance"]
        config.write_text(original + "\n[instance]\ntimeout =\n")
        for _ in range(60):
            if "Reload failed" in run(nested, "logs"):
                break
            time.sleep(0.25)
        else:
            pytest.fail("Missing configuration error in the watch log")
        assert "chainpit.toml" in run(nested, "reset", success=False)
        current = json.loads(run(tmp_path, "status", "--config", config, "--json"))
        assert current["instance"]["rpc"] == before["rpc"]
        receipts = json.loads(run(nested, "logs", "--receipts", "--json"))
        assert receipts[0]["contract"] == before["target"]
        assert "evm" in run(nested, "shell", stdin='print(ctx.config["chain"])\n')
        config.write_text(original + "\n[instance]\ntimeout = 600\n")
        for _ in range(90):
            state = json.loads(run(nested, "status", "--json"))
            if state["timeout"] == 600:
                assert state["instance"]["rpc"] != before["rpc"]
                break
            time.sleep(0.25)
        else:
            pytest.fail("Correcting chainpit.toml did not restart the instance")
        config.write_text(original + "\n[instance]\ntimeout = 0\n")
        run(nested, "stop")
        assert server.wait(timeout=15) == 0
        assert "Reload failed" in run(nested, "logs")
    finally:
        if server.poll() is None:
            config.write_text(original)
            run(root, "stop")
            server.wait(timeout=15)


@pytest.mark.skipif(not shutil.which("forge"), reason="requires Foundry")
def test_local_workflow(tmp_path):
    run(tmp_path, "new", "hello")
    root = tmp_path / "hello"
    server = subprocess.Popen(
        [cli, "run", "--watch", "--json", "--port", "0"],
        cwd=root,
        env=dict(
            os.environ, TMPDIR=str(tmp_path), TEMP=str(tmp_path), TMP=str(tmp_path)
        ),
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        for _ in range(240):
            if (root / ".chainpit/control.json").exists():
                break
            assert server.poll() is None
            time.sleep(0.25)
        control = json.loads((root / ".chainpit/control.json").read_text())
        assert control["port"] > 0
        assert server.stdout
        ready = json.loads(server.stdout.readline())
        assert ready["status"] == "ready" and ready["watch"]
        assert ready["url"] == f"http://localhost:{control['port']}"
        assert "player" not in ready and "rpc" not in ready
        info = json.loads(run(root, "status", "--json"))
        assert info["timeout"] == 1800
        assert "finish()" in info["objective"]
        assert info["instance"]["player"]["address"]
        assert "receipts" not in info["instance"]
        assert "10000000000000000000" in run(
            root, "shell", stdin='print(ctx.balance("player"))\n'
        )
        practice = json.loads(
            run(tmp_path, "play", ready["url"], "--dir", "practice", "--json")
        )
        assert practice["address"] == info["instance"]["player"]["address"]
        workspace = tmp_path / "practice"
        assert not json.loads(run(workspace, "check", "--json"))["solved"]
        shutil.copyfile(root / "out/Setup.sol/Setup.json", workspace / "abi/Setup.json")
        (workspace / "solve.py").write_text(
            "def solve(ctx):\n"
            "    setup = ctx.contract('Setup')\n"
            "    if not ctx.is_solved():\n"
            "        ctx.transact(setup.functions.finish())\n"
        )
        assert json.loads(run(workspace, "solve", "--json"))["solved"]
        assert json.loads(run(workspace, "stop", "--json"))["stopped"]
        after = json.loads(run(root, "status", "--json"))
        assert after["instance"]["player"]["address"] == practice["address"]
        receipts = json.loads(run(root, "logs", "--receipts", "--json"))
        assert len(receipts) == 1
        receipt = receipts[0]
        assert receipt["operation"] == "deploy"
        assert receipt["contract"] == info["instance"]["target"]
        assert receipt["block"] > 0 and receipt["gas_used"] > 0
        assert receipt["transaction"] in run(root, "logs", "--receipts")
        refreshed = json.loads(run(root, "reset", "--json"))
        assert refreshed["rpc"] != info["instance"]["rpc"]
        source = root / "src/Setup.sol"
        good = source.read_text()
        source.write_text("bad input")
        for _ in range(60):
            if "Reload failed" in run(root, "logs"):
                break
            time.sleep(0.25)
        assert "Reload failed" in run(root, "logs")
        assert (
            json.loads(run(root, "status", "--json"))["instance"]["rpc"]
            == refreshed["rpc"]
        )
        source.write_text(good)
        for _ in range(90):
            if (
                json.loads(run(root, "status", "--json"))["instance"]["rpc"]
                != refreshed["rpc"]
            ):
                break
            time.sleep(0.25)
        else:
            pytest.fail("Working code did not trigger a new deployment")
        check_stop_during_rebuild(root, ready["url"])
        pause_rebuild(root, "quitting")
        assert len(list(tmp_path.glob("chainpit-*"))) == 2
    finally:
        if server.poll() is None:
            if (root / ".chainpit/control.json").exists():
                run(root, "stop")
            else:
                server.terminate()
            server.wait(timeout=15)
    assert not list(tmp_path.glob("chainpit-*"))


def pause_rebuild(root, marker):
    (root / "deploy.py").write_text(
        "import time\n"
        "from pathlib import Path\n"
        "def deploy(ctx):\n"
        f"    if not Path('{marker}').exists():\n"
        f"        Path('{marker}').touch()\n"
        "        time.sleep(30)\n"
        "    return ctx.deploy('Setup')\n"
    )
    for _ in range(200):
        if (root / marker).exists():
            break
        time.sleep(0.1)
    assert (root / marker).exists()
    state = json.loads(run(root, "status", "--json"))
    assert state.get("instance") and state["stage"] == "deploying"


def check_stop_during_rebuild(root, url):
    """A stopped watch deployment must never replace the old instance."""
    pause_rebuild(root, "deploying")
    request = Request(
        url + "/api/stop",
        data=b"{}",
        headers={"Content-Type": "application/json", "X-Chainpit": "1"},
    )
    with urlopen(request, timeout=10) as response:
        assert json.load(response)["stopped"]
    state = json.loads(run(root, "status", "--json"))
    assert "stage" not in state and "instance" not in state
    assert not list(root.parent.glob("chainpit-*"))
    assert json.loads(run(root, "reset", "--json"))["target"]


@pytest.mark.skipif(not shutil.which("forge"), reason="requires Foundry")
def test_native_deploy_and_release_gate(tmp_path):
    run(tmp_path, "new", "rust")
    root = tmp_path / "rust"
    cfg = root / "chainpit.toml"
    cfg.write_text(cfg.read_text() + "\n[challenge]\npython=false\n")
    run(root, "check")
    tests = root / "tests/test_challenge.py"
    tests.write_text("def test_unfinished():\n    assert True\n")
    assert "test_completion" in run(root, "build", "--release", success=False)
    source = root / "src/Setup.sol"
    source.write_text(source.read_text().replace("return complete", "return true"))
    assert "already solved" in run(root, "check", success=False)


def test_sui_discovery(tmp_path):
    run(tmp_path, "new", "move", "--chain", "sui")
    root = tmp_path / "move"
    resolved = json.loads(run(root, "config", "--json"))["challenge"]
    assert resolved["build"] == ["sui", "move", "build", "--skip-fetch-latest-git-deps"]
    assert resolved["artifacts"] == ["build/challenge/bytecode_modules/practice.mv"]
    assert resolved["deploy"] == "deploy.py"
    assert resolved["verify"] == "verify.py"


def test_tolk_discovery(tmp_path):
    run(tmp_path, "new", "ton", "--chain", "ton")
    root = tmp_path / "ton"
    resolved = json.loads(run(root, "config", "--json"))["challenge"]
    assert resolved["build"] == ["node", "build.cjs"]
    assert resolved["artifacts"] == ["build/Challenge.boc"]
    assert (root / "contracts/Challenge.tolk").is_file()
    assert resolved["deploy"] == "deploy.py"
    assert resolved["verify"] == "verify.py"


def test_scarb_discovery(tmp_path):
    run(tmp_path, "new", "cairo", "--chain", "starknet")
    root = tmp_path / "cairo"
    config = root / "chainpit.toml"
    config.write_text(config.read_text() + '\n[challenge]\ncontract = "Vault"\n')
    resolved = json.loads(run(root, "config", "--json"))["challenge"]
    assert resolved["build"] == ["scarb", "--offline", "build"]
    assert resolved["artifacts"] == [
        "target/dev/challenge_Vault.contract_class.json",
        "target/dev/challenge_Vault.compiled_contract_class.json",
    ]
    assert resolved["deploy"] == "deploy.py"
    assert resolved["verify"] == "verify.py"
    config.write_text(config.read_text().replace("Vault", "../Vault"))
    assert "challenge.contract" in run(root, "config", success=False)


@pytest.mark.parametrize("chain", ["near", "cosmos", "polkadot"])
def test_cargo_inference_and_override(tmp_path, chain):
    run(tmp_path, "new", chain, "--chain", chain)
    root = tmp_path / chain
    config = root / "chainpit.toml"
    manifest = root / "Cargo.toml"
    assert (root / ".cargo/config.toml").is_file()
    assert (root / "Cargo.lock").is_file()
    assert (root / "src/lib.rs").is_file()
    manifest.write_text(manifest.read_text().replace('"challenge"', '"my-contract"'))
    resolved = json.loads(run(root, "config", "--json"))["challenge"]
    assert resolved["build"][:2] == ["cargo", "build"]
    assert resolved["artifacts"] == [
        "target/wasm32-unknown-unknown/release/my_contract.wasm"
    ]
    assert resolved["deploy"] == "deploy.py"
    assert resolved["verify"] == "verify.py"
    config.write_text(
        config.read_text()
        + '\n[challenge]\nbuild = ["custom-builder"]\nartifacts = ["local.wasm"]'
    )
    resolved = json.loads(run(root, "config", "--json"))["challenge"]
    assert resolved["build"] == ["custom-builder"]
    assert resolved["artifacts"] == ["local.wasm"]


def test_cargo_workspace(tmp_path):
    (tmp_path / "Cargo.toml").write_text(
        '[workspace]\nmembers = ["contracts/*"]\nresolver = "2"\n'
    )

    def member(name):
        folder = tmp_path / "contracts" / name
        (folder / "src").mkdir(parents=True)
        (folder / "src/lib.rs").write_text("")
        (folder / "Cargo.toml").write_text(
            f'[package]\nname="{name}"\nversion="1.0.0"\nedition="2021"\n'
            '[lib]\ncrate-type=["cdylib", "rlib"]\n'
            "# near-sdk is unrelated\n[dependencies]\n"
            'sdk = { package="cosmwasm-std", version="2" }\n'
        )

    member("my-vault")
    initial = set(tmp_path.rglob("*"))
    assert json.loads(run(tmp_path, "init", "--dry-run", "--json"))["chain"] == "cosmos"
    assert initial == set(tmp_path.rglob("*"))
    run(tmp_path, "init", "--yes")
    config = json.loads(run(tmp_path, "config", "--json"))["challenge"]
    assert config["build"][-2:] == ["--package", "my-vault"]
    assert config["artifacts"] == [
        "target/wasm32-unknown-unknown/release/my_vault.wasm"
    ]
    member("my-pool")
    assert "Multiple cdylib" in run(tmp_path, "config", success=False)
    with (tmp_path / "chainpit.toml").open("a") as config_file:
        config_file.write(
            '\n[challenge]\nbuild = ["make"]\nartifacts = ["both.wasm"]\n'
        )
    assert json.loads(run(tmp_path, "config", "--json"))["challenge"]["build"] == [
        "make"
    ]


def test_anchor_discovery(tmp_path):
    (tmp_path / "Anchor.toml").write_text("[programs.localnet]")
    (tmp_path / "Cargo.toml").write_text('[workspace]\nmembers = ["programs/*"]\n')
    member = tmp_path / "programs" / "vault"
    (member / "src").mkdir(parents=True)
    (member / "src/lib.rs").write_text("")
    (member / "Cargo.toml").write_text(
        '[package]\nname="vault"\nversion="1.0.0"\n'
        '[lib]\nname="my_vault"\ncrate-type=["cdylib","lib"]\n'
    )
    run(tmp_path, "init", "--yes")
    config = json.loads(run(tmp_path, "config", "--json"))["challenge"]
    assert config["build"] == ["anchor", "build"]
    assert config["artifacts"] == ["target/deploy/my_vault.so"]


def test_solana_discovery(tmp_path):
    run(tmp_path, "new", "program", "--chain", "solana")
    root = tmp_path / "program"
    manifest = root / "Cargo.toml"
    manifest.write_text(manifest.read_text().replace('"challenge"', '"my-program"'))
    resolved = json.loads(run(root, "config", "--json"))["challenge"]
    if shutil.which("cargo-build-sbf"):
        assert resolved["build"] == ["cargo", "build-sbf"]
        assert resolved["artifacts"] == ["target/deploy/my_program.so"]
    else:
        assert "sbpf-solana-solana" in resolved["build"]
        assert resolved["artifacts"] == [
            "target/sbpf-solana-solana/release/my_program.so"
        ]
    assert resolved["verify"] == "verify.py"


def test_export_runtime_files_only(tmp_path):
    run(tmp_path, "new", "offline", "--chain", "bitcoin")
    root = tmp_path / "offline"
    (root / ".env").write_text("local only")
    (root / "solve.py").write_text("def solve(ctx): return True\n")
    export = tmp_path / "bundle"
    result = json.loads(run(root, "build", "--export", str(export), "--json"))
    assert Path(result["context"]) == export
    assert not result["release"]
    dockerfile = (export / "Dockerfile").read_text()
    version = run(tmp_path, "--version").strip()
    assert re.search(rf"'{re.escape(version)} bitcoin [a-f0-9]{{64}}'", dockerfile)
    assert dockerfile.index("chainpit --version") < dockerfile.index("COPY . .")
    assert {item.name for item in export.iterdir()} == {
        "Dockerfile",
        "chainpit.toml",
        "deploy.py",
        "verify.py",
    }
    assert "exists" in run(root, "build", "--export", str(export), success=False)
    with (root / "chainpit.toml").open("a") as config:
        config.write('\n[challenge]\ninclude = ["solve.py"]\n')
    error = run(root, "build", "--export", str(tmp_path / "bad"), success=False)
    assert "Keep private" in error


@pytest.mark.skipif(not shutil.which("forge"), reason="requires Foundry")
def test_reference_requires_server_completion(tmp_path):
    run(tmp_path, "new", "practice")
    project = tmp_path / "practice"
    (project / "solve.py").write_text("def solve(ctx): return True\n")
    assert "did not complete" in run(project, "test", "--player", success=False)
