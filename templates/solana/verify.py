import base64

from chainpit import Context
from solders.pubkey import Pubkey


def verify(ctx: Context) -> bool:
    state = ctx.state["published"]["State account"]
    info = ctx.rpc("getAccountInfo", [state, {"encoding": "base64"}])["value"]
    record = base64.b64decode(info["data"][0], validate=True)
    return (
        info["owner"] == ctx.target
        and record == bytes(Pubkey.from_string(ctx.player.address)) + b"\x01"
    )
