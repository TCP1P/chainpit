import json

from aptos_sdk.async_client import RestClient
from chainpit import Context


async def verify(ctx: Context) -> bool:
    client = RestClient(ctx.state["rpc"] + "/v1")
    try:
        result = await client.view(
            f"{ctx.target}::practice::is_solved", [], [ctx.player.address]
        )
        return json.loads(result) == [True]
    finally:
        await client.close()
