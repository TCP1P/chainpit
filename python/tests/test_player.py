"""Public session behavior without a simulator or optional chain SDKs."""

import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

import pytest

from chainpit import Challenge, Player
from chainpit import _play as cli
from chainpit.player import CHAINS


@pytest.mark.parametrize("chain", CHAINS)
def test_import(chain):
    env = {
        "CHAIN": chain,
        "RPC_URL": "https://example.invalid",
        "PLAYER_ADDRESS": "guest",
        "TARGET": "sample",
        "PUBLISHED_JSON": '{"example":"public"}',
        "PLAYER_KEY": "disposable",
    }
    ctx = Player.from_env(env)
    assert ctx.chain == chain and ctx.published == {"example": "public"}
    assert ctx.player.address == "guest" and "disposable" not in repr(ctx.player)
    assert not hasattr(ctx, "deployer") and not hasattr(ctx, "deploy")
    assert "client" not in vars(ctx)
    with pytest.raises(RuntimeError, match="browser"):
        ctx.is_solved()


@pytest.mark.parametrize(
    "url", ["ftp://example.org", "https://a@b", "http://host/private", "http://host?q=1"]
)
def test_require_origin(url):
    with pytest.raises(ValueError):
        Challenge(url)


def test_redirect_is_not_followed():
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(302)
            self.send_header("Location", "/")
            self.end_headers()

        def log_message(self, *_):
            pass

    with HTTPServer(("127.0.0.1", 0), Handler) as srv:
        worker = Thread(target=srv.handle_request, daemon=True)
        worker.start()
        with pytest.raises(RuntimeError, match="HTTP 302"):
            Challenge(f"http://127.0.0.1:{srv.server_port}").status()
        worker.join(timeout=2)


def test_lifecycle(monkeypatch):
    calls = []
    info = {
        "chain": "evm",
        "player": {"address": "guest", "key": "disposable"},
        "target": "practice",
        "rpc": "/rpc/" + "a" * 48,
        "ttl": 48,
    }
    state = {"chain": "evm", "development": True}

    def request(action, body=None):
        calls.append(action)
        if action == "status":
            return state
        if action == "start":
            state["instance"] = info
            return info
        if action == "flag":
            return {"solved": False}
        if action == "stop":
            del state["instance"]
            return {"stopped": True}
        pytest.fail("Unknown player action")

    service = Challenge("https://example.invalid")
    monkeypatch.setattr(service, "_request", request)
    with service:
        ctx = service.start()
        assert not ctx.is_solved() and service.flag() is None
        assert service.remaining == 48
        summary = json.dumps(service.status())
        assert "disposable" not in summary and "/rpc/" not in summary
        assert service.start().player == ctx.player
    assert calls.count("start") == calls.count("stop") == 1
    with pytest.raises(RuntimeError, match="No active"):
        service.current()
    state["instance"] = info
    with service:
        assert service.start().player == ctx.player
    assert calls.count("stop") == 1


def test_interrupted_launch(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    service = Challenge("https://example.invalid")
    service._cookie = "a" * 48

    def interrupted(action, body=None):
        assert action == "start"
        assert cli._restore(cli._read())._cookie == service._cookie
        raise TimeoutError

    monkeypatch.setattr(service, "_request", interrupted)
    with pytest.raises(TimeoutError), service:
        cli._launch(service, "sui", {"chain": "sui", "development": True})
    assert not service._owned
    (tmp_path / "chainpit.toml").write_text('chain = "sui"')
    with pytest.raises(ValueError, match="stop"):
        cli._connect({"url": "https://another.invalid", "chain": "sui"})
    with pytest.raises(ValueError, match="stop"):
        cli._connect({"env": True, "chain": "sui"})


def test_watch_recovers_after_edit(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    script = tmp_path / "solve.py"
    script.write_text("def solve(ctx): raise ValueError('private detail')\n")
    service = Challenge("https://example.invalid")
    monkeypatch.setattr(service, "is_solved", lambda: True)
    players = iter(["first", "second"])

    def restore():
        return Player("near", service.url, next(players), "sample", challenge=service)

    def edit(_delay):
        script.write_text("def solve(ctx): assert ctx.player.address == 'second'\n")
        os.utime(script, (1000000000, 1000000000))

    monkeypatch.setattr(cli, "current", restore)
    monkeypatch.setattr(cli.time, "sleep", edit)
    assert cli.run({"command": "solve", "watch": True}) == {"solved": True}
    error = capsys.readouterr().err
    assert "solve.py:1" in error and "private detail" not in error
