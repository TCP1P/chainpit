"""Run in an offline runtime image with a generated sample mounted at /sample."""

import hashlib
import json
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
import time
from http.cookiejar import CookieJar
from itertools import count
from pathlib import Path
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, Request, build_opener

BASE = "http://127.0.0.1:8080"


class Player:
    def __init__(self):
        self.http = build_opener(HTTPCookieProcessor(CookieJar()))

    def request(self, path, data=None, expected=200):
        body = None if data is None else json.dumps(data).encode()
        headers = {"X-Chainpit": "1", "Content-Type": "application/json"}
        try:
            with self.http.open(
                Request(BASE + path, body, headers), timeout=310
            ) as response:
                assert response.status == expected
                assert response.headers["Cache-Control"] == "no-store"
                return json.load(response)
        except HTTPError as error:
            assert error.code == expected, (path.split("/")[1], error.code)
            error.close()

    def start(self, expected=200):
        status = self.request("/api/status")
        assert "instance" not in status
        proof = status["challenge"]
        assert proof and not status["development"]
        nonce = next(
            n
            for n in count()
            if hashlib.sha256(f"{proof}:{n}".encode()).digest()[:2] < b"\x00\x04"
        )
        return self.request("/api/start", {"nonce": nonce}, expected)


def verify_expiry():
    one, two = Player(), Player()
    first = one.start()
    expires = time.monotonic() + first["ttl"]
    assert first["player"]["key"] and first["player"]["address"]
    assert set(first["player"]) == {"address", "key"}
    assert first["target"]
    assert one.request("/api/status")["instance"]["rpc"] == first["rpc"]
    assert one.request("/api/flag", {}) == {"solved": False, "flag": None}
    two.start(expected=409)
    assert "instance" not in two.request("/api/status")
    assert one.request("/api/status")["instance"]["rpc"] == first["rpc"]
    time.sleep(max(0, expires - time.monotonic()))
    # Admission must reclaim the slot immediately, before the periodic sweep.
    second = two.start()
    assert "instance" not in one.request("/api/status")
    one.request(first["rpc"], {}, expected=404)
    assert second["rpc"] != first["rpc"]
    assert second["player"]["address"] != first["player"]["address"]
    assert second["player"]["key"] != first["player"]["key"]
    assert two.request("/api/flag", {}) == {"solved": False, "flag": None}
    assert two.request("/api/stop", {}) == {"stopped": True}
    assert "instance" not in two.request("/api/status")
    two.request(second["rpc"], {}, expected=404)
    print(first["chain"], "session, initial state, capacity, expiry and stop passed")


def assert_live(player, instance):
    """Read the native engine via its player endpoint, without admin metadata."""
    restored = player.request("/api/status")["instance"]
    assert "receipts" not in instance and "receipts" not in restored
    for field in ("rpc", "player", "target"):
        assert restored[field] == instance[field]
    assert player.request("/api/flag", {}) == {"solved": False, "flag": None}
    address = instance["player"]["address"]
    endpoint = instance["rpc"]
    chain = instance["chain"]
    if chain == "aptos":
        url = f"{endpoint}/v1/accounts/{address}/balance/0x1::aptos_coin::AptosCoin"
        assert int(player.request(url)) == 100_000_000
        return
    method, params = {
        "evm": ("eth_getBalance", [address, "latest"]),
        "solana": ("getBalance", [address]),
        "sui": ("suix_getBalance", [address]),
        "ton": ("getAddressBalance", {"address": address}),
        "near": (
            "query",
            {
                "request_type": "view_account",
                "finality": "final",
                "account_id": address,
            },
        ),
        "bitcoin": ("getblockcount", []),
        "polkadot": ("system_health", []),
        "cosmos": ("status", {}),
        "starknet": ("starknet_chainId", []),
    }[chain]
    reply = player.request(
        endpoint, {"jsonrpc": "2.0", "method": method, "params": params, "id": 1}
    )
    assert reply.get("result") is not None, f"{chain} public read failed"
    result = reply["result"]
    if chain == "evm":
        assert int(result, 16) == 10**19
    elif chain == "solana":
        assert result["value"] == 10**10
    elif chain == "sui":
        assert int(result["totalBalance"]) > 0
    elif chain == "ton":
        assert int(result) > 0
    elif chain == "near":
        assert int(result["amount"]) == 10**25
    elif chain == "bitcoin":
        assert result == 102


def submit(instance, player=None):
    """Exercise the sample using only the information shown to a player."""
    if instance["chain"] == "evm":
        from player import finish

        finish(BASE, instance)
    else:
        from chainpit.native import Rpc

        endpoint = BASE + instance["rpc"]
        client = Rpc(endpoint)
        if instance["chain"] == "aptos":
            from aptos_sdk.async_client import ClientConfig, RestClient

            # Two validators on a shared runner can outlast the SDK's 20 s wait.
            client = RestClient(
                endpoint + "/v1",
                ClientConfig(
                    max_gas_amount=200_000,
                    gas_unit_price=100,
                    transaction_wait_in_seconds=90,
                ),
            )
        if instance["chain"] == "starknet":
            from starknet_py.net.full_node_client import FullNodeClient

            client = FullNodeClient(node_url=endpoint)
        if instance["chain"] == "polkadot":
            from substrateinterface import SubstrateInterface

            client = SubstrateInterface(url=endpoint)
        challenge = SimpleNamespace(
            state={**instance, "rpc": endpoint},
            target=instance["target"],
            player=SimpleNamespace(**instance["player"]),
            client=client,
        )
        sample = Path("/sample/tests/test_challenge.py")
        actions = runpy.run_path(str(sample))
        if player is None:
            actions["finish"](challenge)
        else:
            challenge.is_solved = lambda: player.request("/api/flag", {})["solved"]
            actions["test_completion"](challenge)


def verify_completion(player, instance):
    submit(instance, player)
    assert player.request("/api/flag", {}) == {
        "solved": True,
        "flag": os.environ["FLAG"],
    }
    print(instance["chain"], "signed public transaction and flag passed")


def verify_coexistence():
    one, two = Player(), Player()
    first, second = one.start(), two.start()
    assert first["rpc"] != second["rpc"]
    for field in ("address", "key"):
        assert first["player"][field] != second["player"][field]
    assert_live(one, first)
    assert_live(two, second)
    Player().start(expected=409)
    verify_completion(one, first)
    assert_live(two, second)
    one.request("/api/stop", {})
    assert_live(two, second)
    replacement = one.start()
    assert replacement["rpc"] not in (first["rpc"], second["rpc"])
    assert_live(one, replacement)
    two.request("/api/stop", {})
    assert_live(one, replacement)
    one.request("/api/stop", {})
    print(
        first["chain"],
        "two live sessions, independent stop, replacement and public reads passed",
    )


def exercise(project, verify):
    server = subprocess.Popen(["chainpit", "serve"], cwd=project)
    try:
        wait_ready(server)
        verify()
    finally:
        if server.poll() is None:
            server.terminate()
            server.wait(timeout=30)


def wait_ready(server=None):
    for _ in range(150):
        if server is not None and server.poll() is not None:
            raise RuntimeError("Launcher exited before readiness")
        try:
            Player().request("/api/status")
            return
        except OSError:
            time.sleep(0.1)
    raise RuntimeError("Server did not start")


def packaged():
    user = Player()
    info = user.start()
    assert_live(user, info)
    verify_completion(user, info)
    user.request("/api/stop", {})


if __name__ == "__main__":
    if "--submit" in sys.argv:
        submit(json.load(sys.stdin))
    elif "--running" in sys.argv:
        wait_ready()
        packaged()
    elif "--packaged" in sys.argv:
        exercise(Path.cwd(), packaged)
    else:
        for capacity, lifetime, verify in [
            (1, 10, verify_expiry),
            (2, 900, verify_coexistence),
        ]:
            if capacity == 1 and "--coexistence-only" in sys.argv:
                continue
            with tempfile.TemporaryDirectory() as tmp:
                project = shutil.copytree("/sample", Path(tmp) / "project")
                with (project / "chainpit.toml").open("a") as config:
                    config.write(
                        f"\n[instance]\nmax_instances = {capacity}\ntimeout = {lifetime}\n"
                    )
                exercise(project, verify)
