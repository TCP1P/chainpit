from chainpit import Context
from chainpit.cosmos import CosmWasm


def deploy(ctx: Context) -> str:
    client = CosmWasm.from_context(ctx)
    code_id = client.store(ctx.config["challenge"]["artifacts"][0])
    return client.instantiate(code_id, {"player": ctx.player.address})
