from chainpit import Context
from chainpit.polkadot import deploy_contract
from substrateinterface.utils.ss58 import ss58_decode


def deploy(ctx: Context) -> str:
    return deploy_contract(ctx, bytes.fromhex(ss58_decode(ctx.player.address)))
