"""Signed NEAR actions and finalized JSON views for an offline sandbox."""

import base64
import json
from hashlib import sha256
from pathlib import Path
from typing import Any

from base58 import b58decode, b58encode
from nacl.signing import SigningKey

from .context import Account, Context, Receipt
from .native import Rpc


def _vec(data: bytes) -> bytes:
    return len(data).to_bytes(4, "little") + data


def _args(args: dict[str, Any] | None) -> bytes:
    return json.dumps(args or {}, separators=(",", ":")).encode()


def _call(method: str, args: dict[str, Any] | None, gas: int, deposit: int) -> bytes:
    # Borsh Action::FunctionCall, gas units and yoctoNEAR.
    return (
        b"\x02"
        + _vec(method.encode())
        + _vec(_args(args))
        + gas.to_bytes(8, "little")
        + deposit.to_bytes(16, "little")
    )


class Near:
    """Deploy, call and query contracts using the configured sandbox RPC."""

    def __init__(self, rpc: Rpc):
        self.rpc = rpc
        self._ctx: Context | None = None

    @classmethod
    def from_context(cls, ctx: Context) -> "Near":
        """Use the local endpoint and record confirmed setup transactions."""
        client = cls(ctx.rpc)
        client._ctx = ctx
        return client

    def deploy(
        self,
        signer: Account,
        wasm: str | Path,
        *,
        init: str | None = None,
        args: dict[str, Any] | None = None,
    ) -> str:
        """Deploy to the signer's account, optionally initializing in the same transaction."""
        actions = [b"\x01" + _vec(Path(wasm).read_bytes())]
        if init:
            actions.append(_call(init, args, 50_000_000_000_000, 0))
        result = self._send(signer, signer.address, actions)
        if self._ctx is not None:
            self._ctx.record_receipt(
                Receipt("deploy", result["transaction"]["hash"], contract=signer.address)
            )
        return signer.address

    def call(
        self,
        signer: Account,
        target: str,
        method: str,
        args: dict[str, Any] | None = None,
        *,
        gas: int = 50_000_000_000_000,
        deposit: int = 0,
    ) -> dict[str, Any]:
        """Sign a function call and return the finalized transaction outcome."""
        return self._send(signer, target, [_call(method, args, gas, deposit)])

    def transfer(self, signer: Account, target: str, amount: int) -> dict[str, Any]:
        """Transfer yoctoNEAR to a sandbox account and wait for finality."""
        return self._send(signer, target, [b"\x03" + amount.to_bytes(16, "little")])

    def view(self, target: str, method: str, args: dict[str, Any] | None = None) -> Any:
        """Read a JSON return value from the latest finalized block."""
        data = self.rpc(
            "query",
            {
                "request_type": "call_function",
                "account_id": target,
                "method_name": method,
                "args_base64": base64.b64encode(_args(args)).decode(),
                "finality": "final",
            },
        )
        return json.loads(bytes(data["result"]))

    def _send(self, signer: Account, target: str, actions: list[bytes]) -> dict[str, Any]:
        key = SigningKey(b58decode(signer.key.removeprefix("ed25519:"))[:32])
        public = bytes(key.verify_key)
        access = self.rpc(
            "query",
            {
                "request_type": "view_access_key",
                "finality": "final",
                "account_id": signer.address,
                "public_key": "ed25519:" + b58encode(public).decode(),
            },
        )
        tx = (
            _vec(signer.address.encode())
            + b"\0"
            + public
            + (access["nonce"] + 1).to_bytes(8, "little")
            + _vec(target.encode())
            + b58decode(access["block_hash"])
            + len(actions).to_bytes(4, "little")
            + b"".join(actions)
        )
        signed = tx + b"\0" + key.sign(sha256(tx).digest()).signature
        result: dict[str, Any] = self.rpc(
            "send_tx",
            {
                "signed_tx_base64": base64.b64encode(signed).decode(),
                "wait_until": "FINAL",
            },
        )
        if "SuccessValue" not in result["status"]:
            raise RuntimeError(f"NEAR transaction failed: {result['status']}")
        return result
