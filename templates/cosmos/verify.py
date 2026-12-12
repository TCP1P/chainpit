from chainpit import Context
from chainpit.cosmos import CosmWasm


def verify(ctx: Context) -> bool:
    return CosmWasm.from_context(ctx).query(ctx.target, {"is_solved": {}})
