"""Private local account provisioning before the author hook runs."""

import secrets
import time
from typing import Any
from urllib.request import Request, urlopen

from .native import Rpc


def initialize(state: dict[str, Any]) -> None:
    """Create funded accounts and a separate transfer target on a fresh simulator."""
    if state["config"]["chain"] == "solana":
        from solders.keypair import Keypair

        rpc = Rpc(state["rpc"])
        state["target"] = str(Keypair().pubkey())
        for name, amount in state["allocations"].items():
            key = Keypair()
            address = str(key.pubkey())
            state["accounts"][name] = {"address": address, "key": str(key)}
            if int(amount):
                rpc("requestAirdrop", [address, int(amount)])
            if rpc("getBalance", [address])["value"] != int(amount):
                raise ValueError(f"Solana funding mismatch for {name}")
    else:
        from aptos_sdk.account import Account

        state["target"] = "0x" + secrets.token_hex(32)
        for name, amount in state["allocations"].items():
            account = Account.generate()
            address = str(account.address())
            state["accounts"][name] = {"address": address, "key": str(account.private_key)}
            request = Request(f"{state['faucet']}/mint?amount={amount}&address={address}", data=b"")
            with urlopen(request, timeout=30) as response:
                response.read()
            from .native import balance

            # The faucet can return before the transfer appears in REST reads.
            deadline = time.monotonic() + 20
            while (observed := balance(state, address)) != int(amount):
                if time.monotonic() > deadline:
                    raise ValueError(
                        f"Aptos funding mismatch for {name}. Expected {amount} octas, observed {observed}."
                    )
                time.sleep(0.2)
