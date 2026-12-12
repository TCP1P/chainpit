from chainpit import Context
from chainpit.ton import deploy_contract


def deploy(ctx: Context) -> str:
    return deploy_contract(ctx)
