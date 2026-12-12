"""Exercise the public happy path of the generated EVM sample."""

import hashlib
import os
import sys
from itertools import count

import requests
from web3 import Web3


def launch(base):
    user = requests.Session()
    user.headers.update({"x-chainpit": "1"})
    proof = user.get(base + "/api/status", timeout=10).json()["challenge"]
    nonce = next(
        n
        for n in count()
        if hashlib.sha256(f"{proof}:{n}".encode()).digest()[:2] < b"\x00\x04"
    )
    response = user.post(base + "/api/start", json={"nonce": nonce}, timeout=100)
    response.raise_for_status()
    info = response.json()
    assert (
        user.get(base + "/api/status", timeout=10).json()["instance"]["rpc"]
        == info["rpc"]
    )
    return user, info


def flag(base, user):
    return user.post(base + "/api/flag", json={}, timeout=10).json()


def finish(base, info):
    client = Web3(Web3.HTTPProvider(base + info["rpc"]))
    sender = client.eth.account.from_key(info["player"]["key"])
    assert client.eth.get_balance(sender.address) == 10**19
    setup = client.eth.contract(
        address=Web3.to_checksum_address(info["target"]),
        abi=[
            {
                "type": "function",
                "name": "finish",
                "inputs": [],
                "outputs": [],
                "stateMutability": "nonpayable",
            }
        ],
    )
    tx = setup.functions.finish().build_transaction(
        {"from": sender.address, "nonce": 0}
    )
    signed = sender.sign_transaction(tx)
    receipt = client.eth.wait_for_transaction_receipt(
        client.eth.send_raw_transaction(signed.raw_transaction)
    )
    assert receipt.status == 1


if __name__ == "__main__":
    base = sys.argv[1]
    first, info = launch(base)
    users = [first]
    try:
        second, other = launch(base)
        users.append(second)
        assert info["rpc"] != other["rpc"]
        assert info["player"]["address"] != other["player"]["address"]
        assert not flag(base, first)["solved"]
        finish(base, info)
        assert flag(base, first)["flag"] == os.environ["FLAG"]
        assert not flag(base, second)["solved"]
        print("Two independent instances, signed transaction and completion verified.")
    finally:
        for user in users:
            user.post(base + "/api/stop", json={}, timeout=15).raise_for_status()
