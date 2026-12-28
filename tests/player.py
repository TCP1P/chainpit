"""Exercise the public happy path of the generated EVM sample."""

import hashlib
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from itertools import count

import requests

FINISH_ABI = [
    {
        "type": "function",
        "name": "finish",
        "inputs": [],
        "outputs": [],
        "stateMutability": "nonpayable",
    }
]


def sdk_session(base):
    """Check the standalone SDK and authoritative flag on a disposable sample."""
    from chainpit import Challenge

    with Challenge(base) as service:
        ctx = service.start()
        assert service.current().player.address == ctx.player.address
        assert service.remaining > 0 and service.flag() is None
        ctx.transact(ctx.contract(FINISH_ABI).functions.finish())
        assert ctx.is_solved() and service.flag() == os.environ["FLAG"]
    assert not service.status()["active"]
    print("SDK launch, restore, transaction, completion and cleanup passed")


def launch(base, timeout=100):
    user = requests.Session()
    user.headers.update({"x-chainpit": "1"})
    proof = user.get(base + "/api/status", timeout=10).json()["challenge"]
    nonce = next(
        n
        for n in count()
        if hashlib.sha256(f"{proof}:{n}".encode()).digest()[:2] < b"\x00\x04"
    )
    response = user.post(base + "/api/start", json={"nonce": nonce}, timeout=timeout)
    if response.status_code == 409:
        user.close()
        if response.text.startswith("All instances"):
            raise AssertionError(
                "Launch refused because the service was already at capacity"
            )
        raise AssertionError(
            "Launch refused because this player was already starting or running"
        )
    response.raise_for_status()
    info = response.json()
    assert (
        user.get(base + "/api/status", timeout=10).json()["instance"]["rpc"]
        == info["rpc"]
    )
    return user, info


def flag(base, user, timeout=10):
    response = user.post(base + "/api/flag", json={}, timeout=timeout)
    response.raise_for_status()
    return response.json()


def finish(base, info):
    from web3 import Web3

    client = Web3(Web3.HTTPProvider(base + info["rpc"]))
    sender = client.eth.account.from_key(info["player"]["key"])
    assert client.eth.get_balance(sender.address) == 10**19
    setup = client.eth.contract(
        address=Web3.to_checksum_address(info["target"]),
        abi=FINISH_ABI,
    )
    tx = setup.functions.finish().build_transaction(
        {"from": sender.address, "nonce": 0}
    )
    signed = sender.sign_transaction(tx)
    receipt = client.eth.wait_for_transaction_receipt(
        client.eth.send_raw_transaction(signed.raw_transaction)
    )
    assert receipt.status == 1


def play(base, count):
    """Run a group of independent players against one disposable Compose service."""

    def stop(user):
        user.post(base + "/api/stop", json={}, timeout=15).raise_for_status()
        user.close()

    with ThreadPoolExecutor(max_workers=count) as pool:
        started = time.monotonic()
        launches = [pool.submit(launch, base) for _ in range(count)]
        try:
            sessions = [job.result() for job in launches]
            ready = time.monotonic()
            assert len({info["rpc"] for _, info in sessions}) == count
            assert len({info["player"]["address"] for _, info in sessions}) == count
            users = [user for user, _ in sessions]
            assert not any(pool.map(lambda user: flag(base, user)["solved"], users))
            # Hold one player back to check its state after all other transactions.
            list(pool.map(lambda pair: finish(base, pair[1]), sessions[:-1]))
            flags = list(pool.map(lambda user: flag(base, user)["flag"], users))
            assert flags == [os.environ["FLAG"]] * (count - 1) + [None]
            last, info = sessions[-1]
            finish(base, info)
            assert flag(base, last)["flag"] == os.environ["FLAG"]
            done = time.monotonic()
        finally:
            for job in launches:
                if job.exception() is None:
                    stop(job.result()[0])
        print(
            f"{count} players passed · startup {ready - started:.2f}s · "
            f"transactions and checks {done - ready:.2f}s · cleanup {time.monotonic() - done:.2f}s"
        )


if __name__ == "__main__":
    if "--sdk" in sys.argv:
        sdk_session(sys.argv[1])
    else:
        play(sys.argv[1], 5)
