from chainpit import Context
from chainpit.starknet import call


async def verify(ctx: Context) -> bool:
    return await ctx.client.call_contract(call(ctx.target, "is_solved")) == [1]
