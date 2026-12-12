from chainpit import Context
from chainpit.aptos import publish


async def deploy(ctx: Context) -> str:
    return await publish(ctx, "challenge")
