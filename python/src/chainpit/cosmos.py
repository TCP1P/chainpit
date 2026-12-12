"""Local wasmd client for native CosmWasm deployments and smart queries."""

import json
import subprocess
import time
from pathlib import Path
from typing import Any

from .context import Context, Receipt


class CosmWasm:
    """Operate a wasmd test keyring on a Chainpit CometBFT endpoint."""

    def __init__(self, rpc: str, home: str | Path, signer: str = "deployer"):
        self.rpc = rpc
        self.home = str(home)
        self.signer = signer
        self._ctx: Context | None = None

    @classmethod
    def from_context(cls, ctx: Context, signer: str = "deployer") -> "CosmWasm":
        """Use the local simulator keyring with a configured account."""
        client = cls(ctx.state["rpc"], ctx.state["home"], signer)
        client._ctx = ctx
        return client

    def _run(self, *args: str) -> dict[str, Any]:
        result = subprocess.run(
            ["wasmd", *args, "--home", self.home, "--node", self.rpc, "--output", "json"],
            text=True,
            check=False,
            capture_output=True,
            timeout=15,
        )
        if result.returncode:
            detail = result.stderr.replace(self.rpc, "<rpc>").strip().splitlines()
            raise RuntimeError(f"wasmd {args[0]} failed: {' '.join(detail[-3:])[-500:]}")
        data: dict[str, Any] = json.loads(result.stdout)
        if data.get("code"):
            raise RuntimeError(f"wasmd transaction failed: {data.get('raw_log')}")
        return data

    def _submit(self, *args: str) -> dict[str, Any]:
        sent = self._run(
            "tx",
            *args,
            "--from",
            self.signer,
            "--keyring-backend",
            "test",
            "--chain-id",
            "chainpit-1",
            "--gas",
            "10000000",
            "--fees",
            "15000stake",
            "-y",
        )
        deadline = time.monotonic() + 30
        while True:
            try:
                tx = self._run("query", "tx", sent["txhash"])
                break
            except RuntimeError as error:
                if "not found" not in str(error).lower() or time.monotonic() >= deadline:
                    raise
                time.sleep(0.4)
        if self._ctx is not None:
            contract = (
                self._attribute(tx, "instantiate", "_contract_address")
                if args[1] == "instantiate"
                else None
            )
            self._ctx.record_receipt(
                Receipt(args[1], sent["txhash"], int(tx["height"]), int(tx["gas_used"]), contract)
            )
        return tx

    @staticmethod
    def _attribute(tx: dict[str, Any], event: str, key: str) -> str:
        for entry in tx["events"]:
            if entry["type"] == event:
                for item in entry["attributes"]:
                    if item["key"] == key:
                        return str(item["value"])
        raise ValueError(f"Missing {event}.{key} in wasmd receipt")

    def store(self, wasm: str | Path) -> int:
        """Upload a Wasm artifact and return its assigned code ID."""
        tx = self._submit("wasm", "store", str(wasm))
        return int(self._attribute(tx, "store_code", "code_id"))

    def instantiate(self, code_id: int, msg: dict[str, Any], label: str = "challenge") -> str:
        """Instantiate immutable contract code and return its address."""
        tx = self._submit(
            "wasm", "instantiate", str(code_id), json.dumps(msg), "--label", label, "--no-admin"
        )
        return self._attribute(tx, "instantiate", "_contract_address")

    def execute(self, address: str, msg: dict[str, Any]) -> dict[str, Any]:
        """Sign a contract execution and wait for its receipt."""
        return self._submit("wasm", "execute", address, json.dumps(msg))

    def transfer(self, address: str, amount: int) -> dict[str, Any]:
        """Send local stake tokens with the selected signer."""
        return self._submit("bank", "send", self.signer, address, f"{amount}stake")

    def query(self, address: str, msg: dict[str, Any]) -> Any:
        """Return a decoded smart query result."""
        return self._run("query", "wasm", "contract-state", "smart", address, json.dumps(msg))[
            "data"
        ]
