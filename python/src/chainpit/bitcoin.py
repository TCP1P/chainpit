"""Inspect Bitcoin Core regtest payments without a wallet dependency."""

from decimal import Decimal
from typing import Any

from .context import Context


def pending_spend(ctx: Context, txid: str, index: int) -> dict[str, Any] | None:
    """Find the mempool transaction spending one exact output, if present."""
    (entry,) = ctx.rpc("gettxspendingprevout", [[{"txid": txid, "vout": index}]])
    if "spendingtxid" not in entry:
        return None
    tx: dict[str, Any] = ctx.rpc("getrawtransaction", [entry["spendingtxid"], True])
    return tx


def paid_sats(tx: dict[str, Any], address: str) -> int:
    """Sum outputs to one address in integer satoshis."""
    return sum(
        int(Decimal(str(out["value"])) * 100_000_000)
        for out in tx["vout"]
        if out["scriptPubKey"].get("address") == address
    )


def memo_script(message: bytes) -> bytes:
    """Encode a short OP_RETURN memo using one direct push."""
    if not 1 <= len(message) <= 75:
        raise ValueError("A direct push memo needs 1–75 bytes")
    return bytes((0x6A, len(message))) + message
