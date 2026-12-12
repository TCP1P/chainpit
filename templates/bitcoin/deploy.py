import secrets

from chainpit import Context


def deploy(ctx: Context) -> str:
    ctx.publish("Memo", secrets.token_hex(8))
    return ctx.target
