from chainpit import Context


def deploy(ctx: Context):
    """Deploy as the funded deployer and return the contract to check."""
    setup = ctx.deploy("Setup")

    # 1. Optional: set Alice's starting balance. This replaces it without a transaction.
    # alice = ctx.account("alice", balance="2 ether")
    # ctx.publish("Alice", alice.address)

    # 2. Send Alice another 0.5 ETH from the deployer. Use ctx.player to pay the player.
    # payment = ctx.transfer(alice, "0.5 ETH")
    # ctx.log.info("Alice has %s wei after payment %s", ctx.balance(alice), payment.transaction)

    # 3. To fund the contract, enable deposit() in src/Setup.sol and step 1 above.
    # ctx.transact(setup.functions.deposit(), sender=alice, value=ctx.ether("0.25"))

    return setup
