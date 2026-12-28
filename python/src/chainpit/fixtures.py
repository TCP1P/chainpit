"""Isolate each test with a simulator snapshot or a fresh process."""

import json
import os
import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest

from . import Context
from .player import Player


@pytest.fixture
def player() -> Player:
    """Use the current player session. Tests share its live on-chain state."""
    from ._play import current

    return current()


class _Runner:
    child: subprocess.Popen[str] | None = None
    path: Path

    def context(self) -> Context:
        if self.child is None:
            command = [os.environ.get("CHAINPIT_BIN", "chainpit"), "_fixture"]
            if "CHAINPIT_CONFIG" in os.environ:
                command.extend(["--config", os.environ["CHAINPIT_CONFIG"]])
            self.child = subprocess.Popen(
                command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
            )
            assert self.child.stdout is not None
            filename = self.child.stdout.readline().strip()
            if not filename:
                self.close()
                pytest.fail("Fixture startup failed, see Chainpit diagnostics above")
            self.path = Path(filename)
        return Context(json.loads(self.path.read_text(encoding="utf-8")))

    def request(self, operation: str) -> str:
        child = self.child
        assert child is not None and child.stdin is not None and child.stdout is not None
        child.stdin.write(operation + "\n")
        child.stdin.flush()
        return child.stdout.readline().strip()

    def close(self) -> None:
        if self.child:
            child, self.child = self.child, None
            assert child.stdin is not None and child.stdout is not None
            child.stdin.close()
            child.stdout.close()
            child.wait(timeout=15)


@pytest.fixture(scope="session")
def _chainpit_runner() -> Iterator[_Runner]:
    runner = _Runner()
    try:
        yield runner
    finally:
        runner.close()


@pytest.fixture
def challenge(request: pytest.FixtureRequest, _chainpit_runner: _Runner) -> Iterator[Context]:
    """Return a fresh copy of the deployed context and restore state after use."""
    runner = _chainpit_runner
    ctx = runner.context()
    try:
        yield ctx
        if request.node.originalname == "test_completion" or request.node.name == "test_completion":
            if not ctx.is_solved() or runner.request("verify") != "solved":
                pytest.fail("The launcher did not verify completion")
            if marker := os.environ.get("CHAINPIT_COMPLETION"):
                Path(marker).touch()
    finally:
        try:
            result = runner.request("reset")
            if result == "fresh":
                runner.close()
            elif result != "restored":
                pytest.fail("Failed to reset test instance")
        except BaseException:
            runner.close()
            raise
