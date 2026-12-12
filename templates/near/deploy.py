from chainpit import Context
from chainpit.near import Near


def deploy(ctx: Context) -> str:
    return Near.from_context(ctx).deploy(
        ctx.deployer,
        ctx.config["challenge"]["artifacts"][0],
        init="new",
        args={"player": ctx.player.address},
    )
