from chainpit import Context
from chainpit.near import Near


def verify(ctx: Context) -> bool:
    return Near(ctx.rpc).view(ctx.target, "is_solved")
