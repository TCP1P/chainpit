from chainpit import Context
from chainpit.starknet import deploy_contract


async def deploy(ctx: Context) -> str:
    return await deploy_contract(ctx, [int(ctx.player.address, 16)])
