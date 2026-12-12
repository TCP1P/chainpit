"""Publish compiled Move modules and assign objects during Sui setup."""

import base64
import hashlib
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from nacl.signing import SigningKey

from .context import Context, Receipt


def _execute(ctx: Context, method: str, params: list[Any]) -> dict[str, Any]:
    tx = ctx.rpc(method, [ctx.deployer.address, *params])["txBytes"]
    secret = base64.b64decode(ctx.deployer.key, validate=True)
    if len(secret) != 33 or secret[0] != 0:
        raise ValueError("Expected a Sui Ed25519 deployer")
    key = SigningKey(secret[1:])
    intent = b"\0\0\0" + base64.b64decode(tx, validate=True)
    signature = key.sign(hashlib.blake2b(intent, digest_size=32).digest()).signature
    signed = base64.b64encode(b"\0" + signature + bytes(key.verify_key)).decode()
    options = {"showEffects": True, "showObjectChanges": True}
    result = ctx.rpc(
        "sui_executeTransactionBlock", [tx, [signed], options, "WaitForLocalExecution"]
    )
    status = result["effects"]["status"]
    if status["status"] != "success":
        raise RuntimeError(status.get("error", f"{method} failed"))
    return result


def publish(
    ctx: Context,
    *,
    modules: Sequence[str] | None = None,
    dependencies: Sequence[str] = ("0x1", "0x2"),
    gas_budget: int = 100_000_000,
) -> tuple[str, dict[str, list[str]]]:
    """Publish bytecode and return the package ID and created IDs by Move type."""
    paths = modules or ctx.config["challenge"]["artifacts"]
    bytecode = [base64.b64encode(Path(path).read_bytes()).decode() for path in paths]
    result = _execute(ctx, "unsafe_publish", [bytecode, list(dependencies), None, str(gas_budget)])
    changes = result["objectChanges"]
    (package,) = [item["packageId"] for item in changes if item["type"] == "published"]
    objects: dict[str, list[str]] = {}
    for item in changes:
        if item["type"] == "created":
            objects.setdefault(item["objectType"], []).append(item["objectId"])
    ctx.record_receipt(Receipt("publish", result["digest"], contract=package))
    return package, objects


def transfer(ctx: Context, object_id: str, recipient: str, *, gas_budget: int = 10_000_000) -> None:
    """Transfer a deployer-owned object to a player or named account."""
    result = _execute(ctx, "unsafe_transferObject", [object_id, None, str(gas_budget), recipient])
    ctx.record_receipt(Receipt("transfer", result["digest"]))
