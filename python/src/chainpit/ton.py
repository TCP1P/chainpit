"""Deploy and inspect contracts in Chainpit's TON Sandbox."""

from base64 import b64encode
from pathlib import Path

from .context import Context, Receipt


def deploy_contract(
    ctx: Context,
    *,
    code: str | None = None,
    data: bytes | None = None,
    body: bytes | None = None,
    value: int = 100_000_000,
) -> str:
    """Deploy a BOC. Default data contains the player address and a false bit."""
    path = Path(code or ctx.config["challenge"]["artifacts"][0])
    result = ctx.rpc(
        "chainpit_deploy",
        {
            "code": b64encode(path.read_bytes()).decode(),
            "data": b64encode(data).decode() if data else None,
            "body": b64encode(body).decode() if body else None,
            "value": str(value),
        },
    )
    address = str(result["address"])
    ctx.record_receipt(Receipt("deploy", result["transaction"], contract=address))
    return address


def get_int(ctx: Context, method: str, address: str | None = None) -> int:
    """Call a zero-argument getter returning one TVM integer."""
    result = ctx.rpc(
        "runGetMethod", {"address": address or ctx.target, "method": method, "stack": []}
    )
    if result["exit_code"] != 0:
        raise RuntimeError(f"TON getter {method} exited with {result['exit_code']}")
    ((kind, raw),) = result["stack"]
    if kind != "num":
        raise TypeError(f"TON getter {method} must return an integer")
    return int(raw, 16)
