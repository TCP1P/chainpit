from chainpit import Context


def verify(ctx: Context) -> bool:
    task = ctx.state["published"]["Challenge object"]
    data = ctx.rpc("sui_getObject", [task, {"showContent": True}])["data"]
    content = data["content"]
    return (
        data["objectId"] == task
        and content["type"] == f"{ctx.target}::practice::Challenge"
        and content["fields"]["solved"] is True
    )
