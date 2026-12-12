from chainpit import Context
from chainpit.bitcoin import memo_script, paid_sats, pending_spend


def verify(ctx: Context) -> bool:
    info = ctx.state["published"]
    tx = pending_spend(ctx, info["Funding transaction"], int(info["Output index"]))
    if not tx or paid_sats(tx, ctx.target) < 1_000_000:
        return False
    script = memo_script(info["Memo"].encode()).hex()
    return any(out["scriptPubKey"]["hex"] == script for out in tx["vout"])
