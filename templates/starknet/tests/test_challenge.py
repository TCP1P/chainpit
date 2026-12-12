import asyncio

from chainpit.starknet import call, signer


def test_initial_state(challenge):
    assert not challenge.is_solved()


def finish(challenge):
    async def send():
        player = await signer(challenge.client, challenge.player)
        result = await player.execute_v3(
            calls=call(challenge.target, "finish"), auto_estimate=True
        )
        await challenge.client.wait_for_tx(result.transaction_hash)

    asyncio.run(send())


def test_completion(challenge):
    finish(challenge)
    assert challenge.is_solved()
