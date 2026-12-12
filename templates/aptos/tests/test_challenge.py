import asyncio

from aptos_sdk.account import Account
from aptos_sdk.transactions import EntryFunction, TransactionPayload


def test_initial_state(challenge):
    assert challenge.balance("player") == challenge.allocation()
    assert not challenge.is_solved()


def finish(challenge):
    async def send():
        client = challenge.client
        try:
            sender = Account.load_key(challenge.player.key)
            call = EntryFunction.natural(
                f"{challenge.target}::practice", "finish", [], []
            )
            signed = await client.create_bcs_signed_transaction(
                sender, TransactionPayload(call)
            )
            tx = await client.submit_bcs_transaction(signed)
            await client.wait_for_transaction(tx)
        finally:
            await client.close()

    asyncio.run(send())


def test_completion(challenge):
    finish(challenge)
    assert challenge.is_solved()
