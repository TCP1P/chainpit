from chainpit import Context


def deploy(ctx: Context):
    """Deploy as the funded deployer and return the contract to check."""
    setup = ctx.deploy("Setup")

    # 1. Optional: set Alice's starting balance. This replaces it without a transaction.
    # alice = ctx.account("alice", balance="2 ether")
    # ctx.publish("Alice", alice.address)

    # 2. With Alice above, send her another 0.5 ETH. Anvil signs for its deployer.
    # from chainpit import Receipt
    #
    # eth = ctx.client.eth
    # payment = {"from": ctx.deployer.address, "to": alice.address, "value": ctx.ether("0.5")}
    # tx = eth.send_transaction(payment)
    # receipt = eth.wait_for_transaction_receipt(tx)
    # if not receipt.status:
    #     raise RuntimeError("Funding Alice reverted")
    # tx_id = ctx.client.to_hex(tx)
    # ctx.record_receipt(Receipt("transfer", tx_id, receipt.blockNumber, receipt.gasUsed))
    # ctx.log.info("Alice has %s wei after payment %s", ctx.balance(alice), tx_id)

    # 3. To fund the contract, enable deposit() in src/Setup.sol and step 1 above.
    # ctx.transact(setup.functions.deposit(), sender=alice, value=ctx.ether("0.25"))

    return setup
