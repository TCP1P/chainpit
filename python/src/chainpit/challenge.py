"""Single-player access to Chainpit's public HTTP API."""

import hashlib
import json
import re
from http.client import HTTPConnection, HTTPSConnection
from http.cookies import SimpleCookie
from typing import Any, Self
from urllib.parse import urlsplit

from .player import CHAINS, Player


def _proof(challenge: str) -> int:
    """Use the same nonce format and threshold as the browser."""
    if not re.fullmatch(r"[0-9a-f]{64}", challenge):
        raise ValueError("Invalid Chainpit challenge")
    for nonce in range(1 << 20):
        if hashlib.sha256(f"{challenge}:{nonce}".encode()).digest()[:2] < b"\x00\x04":
            return nonce
    raise RuntimeError("Proof limit exceeded")


class Challenge:
    """One public Chainpit session. A context manager stops only launches it owns."""

    def __init__(self, url: str):
        parsed = urlsplit(url)
        if (
            parsed.scheme not in ("https", "http")
            or not parsed.hostname
            or parsed.username is not None
            or parsed.path not in ("", "/")
            or parsed.query
            or parsed.fragment
            or "\\" in url
            or any(c.isspace() for c in url)
        ):
            raise ValueError("Use the challenge origin, such as https://ctf.example.org")
        self.url = f"{parsed.scheme}://{parsed.netloc}"
        self._cookie = ""
        self._owned = False

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc: object) -> None:
        if self._owned:
            self.stop()

    def _request(self, action: str, body: dict[str, int] | None = None) -> dict[str, Any]:
        parsed = urlsplit(self.url)
        transport = HTTPSConnection if parsed.scheme == "https" else HTTPConnection
        conn = transport(parsed.netloc, timeout=310 if action == "start" else 30)
        headers = {"Content-Type": "application/json", "X-Chainpit": "1"}
        if self._cookie:
            headers["Cookie"] = f"chainpit={self._cookie}"
        try:
            conn.request(
                "GET" if body is None else "POST",
                f"/api/{action}",
                None if body is None else json.dumps(body),
                headers,
            )
            response = conn.getresponse()
            if response.status != 200:
                hint = {
                    403: "Check proof or HTTPS settings.",
                    404: "Check the URL or reconnect.",
                    409: "Already launching or at capacity. Check status and retry.",
                    410: "Instance expired. Reconnect.",
                }.get(response.status, "Check the service.")
                raise RuntimeError(f"Chainpit {action} returned HTTP {response.status}. {hint}")
            if action == "status":
                cookies: SimpleCookie = SimpleCookie()
                cookies.load(response.getheader("Set-Cookie", ""))
                if "chainpit" in cookies:
                    item = cookies["chainpit"]
                    if item["secure"] and parsed.scheme != "https":
                        raise ValueError("This challenge requires HTTPS")
                    if not re.fullmatch(r"[0-9a-f]{48}", item.value):
                        raise ValueError("Invalid Chainpit session")
                    self._cookie = item.value
            result = json.loads(response.read(1024 * 1024))
            if not isinstance(result, dict):
                raise TypeError("Expected a Chainpit JSON object")
            return result
        finally:
            conn.close()

    def _status(self) -> dict[str, Any]:
        data = self._request("status")
        if data.get("chain") not in CHAINS:
            raise ValueError("Unsupported Chainpit network")
        return data

    def status(self) -> dict[str, Any]:
        """Return public metadata and a credential-free session summary."""
        data = self._status()
        instance = data.get("instance", {})
        return {
            **{k: data.get(k) for k in ("name", "chain", "objective", "timeout", "stage")},
            "active": bool(instance),
            "remaining": instance.get("ttl", 0),
            "address": instance.get("player", {}).get("address"),
            "target": instance.get("target"),
        }

    @property
    def remaining(self) -> int:
        """Seconds remaining according to the server."""
        return int(self.status()["remaining"])

    def _player(self, info: dict[str, Any]) -> Player:
        rpc = info.get("rpc", "")
        if not re.fullmatch(r"/rpc/[a-f0-9]{48}", rpc):
            raise ValueError("Invalid player endpoint. Check the launch status.")
        return Player(
            info["chain"],
            self.url + rpc,
            info["player"]["address"],
            info["target"],
            key=info["player"]["key"],
            published=info.get("published"),
            chain_id=info.get("chainId"),
            challenge=self,
        )

    def current(self) -> Player:
        """Restore a running player without starting a new instance."""
        instance = self._status().get("instance")
        if not instance:
            raise RuntimeError("No active instance. Run chainpit connect.")
        return self._player(instance)

    def start(self) -> Player:
        """Restore this session or request one fresh instance using normal proof of work."""
        return self._resume(self._status())[0]

    def _resume(self, data: dict[str, Any]) -> tuple[Player, int]:
        if data.get("instance"):
            info = data["instance"]
            return self._player(info), int(info["ttl"])
        if data.get("stage"):
            raise RuntimeError("Launch in progress. Check status and reconnect shortly.")
        if not data.get("development") and not self._cookie:
            raise ValueError("Missing Chainpit session cookie")
        body = {} if data.get("development") else {"nonce": _proof(data["challenge"])}
        info = self._request("start", body)
        self._owned = True
        return self._player(info), int(info["ttl"])

    def is_solved(self) -> bool:
        """Ask the server to verify completion without printing the flag."""
        return self._request("flag", {})["solved"] is True

    def flag(self) -> str | None:
        """Return the official flag only after verified completion."""
        result = self._request("flag", {})
        return result["flag"] if result.get("solved") is True else None

    def stop(self) -> None:
        """Release the current instance."""
        if self._request("stop", {}).get("stopped") is not True:
            raise RuntimeError("Stop was not acknowledged")
        self._owned = False
