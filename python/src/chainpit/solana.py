"""Signed Solana transactions and loader-v3 deployment on a local simulator."""

import base64
import struct
import time
from pathlib import Path

from solders.hash import Hash
from solders.instruction import AccountMeta, Instruction
from solders.keypair import Keypair
from solders.pubkey import Pubkey
from solders.system_program import ID as SYSTEM
from solders.system_program import CreateAccountParams, create_account
from solders.sysvar import CLOCK, RENT
from solders.transaction import Transaction

from chainpit import Account, Context, Receipt
from chainpit.native import Rpc

LOADER = Pubkey.from_string("BPFLoaderUpgradeab1e11111111111111111111111")


def send(rpc: Rpc, payer: Account, instructions: list[Instruction], *signers: Keypair) -> str:
    """Sign a transaction, submit it over HTTP and wait for execution."""
    owner = Keypair.from_base58_string(payer.key)
    block = Hash.from_string(rpc("getLatestBlockhash", [])["value"]["blockhash"])
    tx = Transaction.new_signed_with_payer(instructions, owner.pubkey(), [owner, *signers], block)
    encoded = base64.b64encode(bytes(tx)).decode()
    signature = str(rpc("sendTransaction", [encoded, {"encoding": "base64"}]))
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        status = rpc("getSignatureStatuses", [[signature]])["value"][0]
        if status is not None:
            if status["err"] is not None:
                raise RuntimeError(f"Solana transaction failed: {status['err']}")
            return signature
        time.sleep(0.05)
    raise TimeoutError("Solana transaction was not processed within 10 seconds")


def allocate(ctx: Context, key: Pubkey, owner: Pubkey, size: int) -> Instruction:
    """Create a rent-exempt account using the deployer as payer."""
    rent = ctx.rpc("getMinimumBalanceForRentExemption", [size])
    return create_account(
        CreateAccountParams(
            from_pubkey=Pubkey.from_string(ctx.deployer.address),
            to_pubkey=key,
            lamports=rent,
            space=size,
            owner=owner,
        )
    )


def deploy_program(ctx: Context, path: str | None = None) -> Pubkey:
    """Upload a compiled SBF program and revoke its upgrade authority."""
    code = Path(path or ctx.config["challenge"]["artifacts"][0]).read_bytes()
    payer = Pubkey.from_string(ctx.deployer.address)
    buffer, program = Keypair(), Keypair()
    address = program.pubkey()
    program_data, _ = Pubkey.find_program_address([bytes(address)], LOADER)
    authority = AccountMeta(payer, True, False)
    staging = AccountMeta(buffer.pubkey(), False, True)
    data = AccountMeta(program_data, False, True)
    # Loader-v3 uses bincode u32 variants and u64 vector lengths.
    initialize = Instruction(
        LOADER, struct.pack("<I", 0), [staging, AccountMeta(payer, False, False)]
    )
    create = allocate(ctx, buffer.pubkey(), LOADER, 37 + len(code))
    send(ctx.rpc, ctx.deployer, [create, initialize], buffer)
    for offset in range(0, len(code), 900):
        chunk = code[offset : offset + 900]
        write = struct.pack("<IIQ", 1, offset, len(chunk)) + chunk
        send(ctx.rpc, ctx.deployer, [Instruction(LOADER, write, [staging, authority])])
    accounts = [
        AccountMeta(payer, True, True),
        data,
        AccountMeta(address, False, True),
        staging,
        AccountMeta(RENT, False, False),
        AccountMeta(CLOCK, False, False),
        AccountMeta(SYSTEM, False, False),
        authority,
    ]
    deploy = Instruction(LOADER, struct.pack("<IQ", 2, len(code)), accounts)
    create = allocate(ctx, address, LOADER, 36)
    tx = send(ctx.rpc, ctx.deployer, [create, deploy], program)
    ctx.record_receipt(Receipt("deploy", tx, contract=str(address)))
    seal = Instruction(LOADER, struct.pack("<I", 4), [data, authority])
    tx = send(ctx.rpc, ctx.deployer, [seal])
    ctx.record_receipt(Receipt("finalize", tx, contract=str(address)))
    return address
