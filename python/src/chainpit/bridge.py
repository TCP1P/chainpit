"""Versioned, one-shot launch bridge. Only the supervisor reads the result file."""

import asyncio
import code
import json
import logging
import runpy
import sys
from contextlib import redirect_stdout
from pathlib import Path

from . import Context


def deploy_challenge(ctx: Context, script: str) -> None:
    """Run ordered setup hooks with a shared context and async event loop."""
    with asyncio.Runner() as runner:
        for file in ctx.config["challenge"].get("before_deploy", []):
            setup = runpy.run_path(file).get("setup")
            if not callable(setup):
                raise TypeError(f"{file} must export setup(ctx)")
            result = setup(ctx)
            if asyncio.iscoroutine(result):
                result = runner.run(result)
            if result is not None:
                raise TypeError(f"{file} setup(ctx) must return None")
        deploy = runpy.run_path(script).get("deploy")
        if not callable(deploy):
            raise TypeError(f"{script} must export deploy(ctx)")
        result = deploy(ctx)
        if asyncio.iscoroutine(result):
            result = runner.run(result)
        ctx.state["target"] = getattr(result, "address", result)
        if not isinstance(ctx.state["target"], str):
            raise TypeError("deploy(ctx) must return a contract or address")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    mode, filename = sys.argv[1:]
    path = Path(filename)
    state = json.loads(path.read_text(encoding="utf-8"))
    if mode == "deploy" and state["config"]["chain"] in ("solana", "aptos"):
        from .provision import initialize

        initialize(state)
    ctx = Context(state)
    if mode == "shell":
        code.interact(
            "Chainpit development shell · ctx, player, client",
            local={
                "ctx": ctx,
                "player": ctx.player,
                "client": ctx.client,
            },
        )
        return
    sys.path.insert(0, str(Path.cwd()))
    if mode == "verify":
        with redirect_stdout(sys.stderr):
            solved = ctx.is_solved()
        print(json.dumps({"protocol": 1, "solved": solved}))
        return
    try:
        if not (script := ctx.config["challenge"].get("deploy")):
            return
        deploy_challenge(ctx, script)
    finally:
        path.write_text(json.dumps(ctx.state), encoding="utf-8")


if __name__ == "__main__":
    main()
