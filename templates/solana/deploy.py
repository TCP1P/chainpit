from chainpit import Context, Receipt
from chainpit.solana import allocate, deploy_program, send
from solders.instruction import AccountMeta, Instruction
from solders.keypair import Keypair
from solders.pubkey import Pubkey


def deploy(ctx: Context) -> str:
    # 1. Optional: add [accounts.alice] with balance = "2 SOL" to chainpit.toml.
    # 2. Send another 0.5 SOL from the deployer before initializing the program.
    # from solders.system_program import TransferParams, transfer
    #
    # alice = ctx.account("alice")
    # params = TransferParams(
    #     from_pubkey=Pubkey.from_string(ctx.deployer.address),
    #     to_pubkey=Pubkey.from_string(alice.address),
    #     lamports=500_000_000,
    # )
    # signature = send(ctx.rpc, ctx.deployer, [transfer(params)])
    # ctx.record_receipt(Receipt("transfer", signature))
    # ctx.publish("Alice", alice.address)

    program = deploy_program(ctx)
    state = Keypair()
    player = Pubkey.from_string(ctx.player.address)
    create = allocate(ctx, state.pubkey(), program, 33)
    accounts = [
        AccountMeta(state.pubkey(), True, True),
        AccountMeta(player, False, False),
    ]
    init = Instruction(program, b"\x00", accounts)
    tx = send(ctx.rpc, ctx.deployer, [create, init], state)
    ctx.record_receipt(Receipt("initialize", tx, contract=str(program)))
    ctx.publish("State account", str(state.pubkey()))
    return str(program)
