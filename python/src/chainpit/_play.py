"""Player CLI worker, invoked by the development binary only."""

import asyncio
import code
import json
import logging
import os
import re
import runpy
import sys
import tempfile
import time
import traceback
from pathlib import Path
from typing import Any

from .challenge import Challenge
from .player import CHAINS, Player

SESSION = Path(".chainpit/session.json")
STARTER = """from chainpit import Player


def solve(ctx: Player):
    # Use only the disposable account assigned by the challenge.
    ctx.log.info("Playing %s as %s", ctx.chain, ctx.player.address)
    ctx.log.info("Target %s", ctx.target)
    # ctx.log.info("Balance in base units: %s", ctx.balance())
    # Read ctx.published for hints. Use ctx.client for the native SDK.
"""
TEST = """from chainpit import Player


def test_player(player: Player):
    assert player.player.address and player.target
"""


def scaffold(directory: Path, chain: str) -> None:
    if chain not in CHAINS:
        raise ValueError("Unknown chain. Run chainpit chains.")
    directory.mkdir(parents=True, exist_ok=False)
    for name in ("abi", "contracts", "tests"):
        (directory / name).mkdir()
    (directory / "chainpit.toml").write_text(f'mode = "player"\nchain = "{chain}"\n')
    (directory / ".gitignore").write_text(
        ".chainpit/\n.env\n.venv/\n__pycache__/\n.pytest_cache/\n"
    )
    script = STARTER
    if chain == "evm":
        script += '    # setup = ctx.contract("Setup")  # Put the public ABI in abi/Setup.json\n'
    (directory / "solve.py").write_text(script)
    (directory / "tests/test_solution.py").write_text(TEST)


def _save(data: dict[str, str]) -> None:
    SESSION.parent.mkdir(mode=0o700, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=SESSION.parent, delete=False) as f:
        json.dump(data, f)
    Path(f.name).replace(SESSION)


def _read() -> dict[str, str]:
    if not SESSION.exists():
        raise ValueError("Run chainpit connect URL in this workspace first.")
    data: dict[str, str] = json.loads(SESSION.read_text())
    return data


def _restore(data: dict[str, str]) -> Challenge:
    if "url" not in data:
        raise ValueError("Use connect --env or connect --from-json FILE to refresh this import.")
    service = Challenge(data["url"])
    cookie = data.get("cookie", "")
    if cookie and not re.fullmatch("[a-f0-9]{48}", cookie):
        raise ValueError("Invalid session. Reconnect to the challenge.")
    service._cookie = cookie
    return service


def _manual(data: dict[str, str]) -> Player:
    if "file" in data:
        return Player.from_env(json.loads(Path(data["file"]).read_text(encoding="utf-8-sig")))
    return Player.from_env()


def current() -> Player:
    """Restore a workspace connection without provisioning a new account."""
    data = _read()
    ctx = _restore(data).current() if "url" in data else _manual(data)
    if data.get("chain", ctx.chain) != ctx.chain:
        raise ValueError("The connected chain changed. Check the connection and reconnect.")
    return ctx


def _summary(ctx: Player) -> dict[str, Any]:
    return {"chain": ctx.chain, "address": ctx.player.address, "target": ctx.target}


def _launch(service: Challenge, chain: str, status: dict[str, Any]) -> dict[str, Any]:
    if status["chain"] != chain:
        raise ValueError("The server chain differs from this workspace.")
    # Persist the session before POST so a dropped response can be restored.
    session = {"url": service.url, "cookie": service._cookie, "chain": chain}
    if status.get("development"):
        session["attached"] = "1"
    _save(session)
    if not status.get("instance") and not status.get("stage"):
        if not status.get("development"):
            print("Computing proof of work and launching your instance…", file=sys.stderr)
        else:
            print("Starting a local instance…", file=sys.stderr)
    ctx, ttl = service._resume(status)
    return {
        **_summary(ctx),
        "remaining": ttl,
        "active": True,
        "name": status.get("name"),
        "objective": status.get("objective"),
    }


def _connect(args: dict[str, Any]) -> dict[str, Any]:
    chain = args["chain"]
    saved = _read() if SESSION.exists() else {}
    service = Challenge(args["url"]) if args.get("url") else None
    if saved.get("url") and (
        args.get("env") or args.get("file") or (service and service.url != saved["url"])
    ):
        raise ValueError("Run chainpit stop before switching connections.")
    manual = None
    if args.get("file"):
        manual = {"file": args["file"]}
    elif args.get("env"):
        manual = {"env": "1"}
    elif not service and saved and "url" not in saved:
        manual = saved
    if manual:
        ctx = _manual(manual)
        if ctx.chain != chain:
            raise ValueError("The imported chain differs from this workspace.")
        _save({**manual, "chain": chain})
        return {**_summary(ctx), "manual": True}
    if saved.get("url") or not service:
        service = _restore(saved or _read())
    return _launch(service, chain, service._status())


def _solve(ctx: Player, path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise ValueError("Create solve.py with def solve(ctx) first.")
    sys.path.insert(0, str(path.resolve().parent))
    try:
        callback = runpy.run_path(str(path)).get("solve")
        if not callable(callback):
            raise TypeError("Define solve(ctx) in your solution script.")
        result = callback(ctx)
        if asyncio.iscoroutine(result):
            asyncio.run(result)
    finally:
        sys.path.pop(0)
    if ctx._challenge is None:
        return {"manual": True, "message": "Script finished. Check completion in the browser."}
    return {"solved": ctx.is_solved()}


def run(args: dict[str, Any]) -> dict[str, Any]:
    command = args["command"]
    if command == "play":
        service = Challenge(args["url"]) if args.get("url") else None
        info = service._status() if service else {}
        chain = info.get("chain", args.get("chain") or "evm")
        if args.get("chain") and args["chain"] != chain:
            raise ValueError("The requested chain differs from the server.")
        slug = re.sub("[^a-z0-9]+", "-", str(info.get("name", "practice")).lower()).strip("-")
        directory = Path(args.get("dir") or slug[:64] or "practice")
        scaffold(directory, chain)
        os.chdir(directory)
        if service:
            print(
                f"Workspace created in {directory}. To retry, run chainpit connect there.",
                file=sys.stderr,
            )
        result = _launch(service, chain, info) if service else {"chain": chain}
        return {
            **result,
            "workspace": str(directory),
            "next": "Enter the workspace, edit solve.py and run chainpit solve."
            if service
            else "Enter the workspace and run chainpit connect URL.",
        }
    if command == "connect":
        return _connect(args)
    if command == "reference":
        service = Challenge(args["url"])
        ctx = service.start()
        if ctx.is_solved():
            raise ValueError("Expected a fresh unsolved instance")
        return _solve(ctx, Path("solve.py"))
    if command in ("stop", "status", "check"):
        data = _read()
        if command == "stop":
            if "url" in data and not data.get("attached"):
                _restore(data).stop()
            SESSION.unlink()
            return {"stopped": True}
        if command == "check":
            return {"solved": current().is_solved()}
        if "url" in data:
            return _restore(data).status()
        return {**_summary(current()), "manual": True}
    if command == "test":
        import pytest

        options = ["-p", "chainpit.fixtures", "tests", "-q"]
        if args.get("filter"):
            options += ["-k", args["filter"]]
        os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
        if pytest.main(options):
            raise ValueError("Player tests failed")
        return {"tests": "pass"}
    if command == "shell":
        ctx = current()

        class Shell(dict[str, Any]):
            def __missing__(self, name: str) -> Any:
                # Inspect the session without importing a native client or opening RPC.
                if name == "client":
                    return ctx.client
                raise KeyError(name)

        code.interact(
            "Chainpit player shell · ctx, player, client, challenge",
            local=Shell(ctx=ctx, player=ctx.player, challenge=ctx._challenge),
        )
        return {}
    path = Path(args.get("script") or "solve.py")
    if not args.get("watch") or not path.is_file():
        return _solve(current(), path)
    stamp = None
    while True:
        try:
            next_stamp = path.stat().st_mtime_ns
        except FileNotFoundError:  # Editors may briefly replace the file.
            time.sleep(0.5)
            continue
        if next_stamp != stamp:
            stamp = next_stamp
            ctx = current()
            try:
                result = _solve(ctx, path)
                if result.get("solved"):
                    return result
                print("Waiting for edits to the solution…", flush=True)
            except Exception as e:  # noqa: BLE001 - keep watching after user script errors
                print(diagnostic(e), file=sys.stderr, flush=True)
        time.sleep(0.5)


def diagnostic(error: Exception) -> str:
    if isinstance(error, FileExistsError):
        return "Workspace exists. Use --dir with a new name or run chainpit connect inside it."
    if isinstance(error, ModuleNotFoundError):
        return f"Missing module {error.name}. Install the matching SDK extra."
    frames = traceback.extract_tb(error.__traceback__)
    for frame in reversed(frames):
        if frame.filename == "<frozen runpy>":
            break
        if Path(frame.filename).name == "solve.py":
            return (
                f"solve.py:{frame.lineno} · {type(error).__name__}. Inspect ctx in chainpit shell."
            )
    if (
        frames
        and Path(frames[-1].filename).name in ("_play.py", "challenge.py", "player.py")
        and type(error) in (RuntimeError, ValueError, ImportError, TypeError)
    ):
        return str(error)
    return f"{type(error).__name__}. Check the connection and installed chain tools."


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    logging.getLogger("chainpit.player").setLevel(logging.INFO)
    try:
        result = run(json.loads(sys.argv[1]))
    except Exception as error:  # noqa: BLE001 - redact third-party and user script errors
        result = {"error": diagnostic(error)}
    Path(sys.argv[2]).write_text(json.dumps(result), encoding="utf-8")
