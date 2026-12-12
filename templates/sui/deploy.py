from chainpit import Context
from chainpit.sui import publish, transfer


def deploy(ctx: Context) -> str:
    package, objects = publish(ctx)
    (task,) = objects[f"{package}::practice::Challenge"]
    transfer(ctx, task, ctx.player.address)
    ctx.publish("Challenge object", task)
    return package
