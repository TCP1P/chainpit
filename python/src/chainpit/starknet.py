"""Cairo deployment and signed transactions with starknet-py."""

import json
from pathlib import Path
from typing import Any

from starknet_py.contract import Contract
from starknet_py.hash.selector import get_selector_from_name
from starknet_py.net.account.account import Account as StarkAccount
from starknet_py.net.client_models import Call
from starknet_py.net.full_node_client import FullNodeClient
from starknet_py.net.signer.stark_curve_signer import KeyPair

from .context import Account, Context, Receipt


async def signer(client: FullNodeClient, account: Account) -> StarkAccount:
    """Bind a provisioned account to this instance's chain ID."""
    return StarkAccount(
        address=int(account.address, 16),
        client=client,
        key_pair=KeyPair.from_private_key(int(account.key, 16)),
        chain=int(await client.get_chain_id(), 16),
    )


def call(address: str, name: str, *calldata: int) -> Call:
    """Build a Cairo call with raw felt arguments."""
    return Call(
        to_addr=int(address, 16),
        selector=get_selector_from_name(name),
        calldata=list(calldata),
    )


async def deploy_contract(
    ctx: Context,
    args: list[Any] | None = None,
    *,
    artifacts: tuple[str, str] | None = None,
) -> str:
    """Declare a Sierra/CASM pair and deploy through the universal deployer."""
    sierra_path, casm_path = artifacts or ctx.config["challenge"]["artifacts"]
    sierra = Path(sierra_path).read_text(encoding="utf-8")
    account = await signer(ctx.client, ctx.deployer)
    declared = await Contract.declare_v3(
        account=account,
        compiled_contract=sierra,
        compiled_contract_casm=Path(casm_path).read_text(encoding="utf-8"),
        auto_estimate=True,
    )
    await declared.wait_for_acceptance()
    ctx.record_receipt(Receipt("declare", hex(declared.hash)))
    deployed = await Contract.deploy_contract_v3(
        account=account,
        class_hash=declared.class_hash,
        abi=json.loads(sierra)["abi"],
        constructor_args=args,
        auto_estimate=True,
    )
    await deployed.wait_for_acceptance()
    address = hex(deployed.deployed_contract.address)
    ctx.record_receipt(Receipt("deploy", hex(deployed.hash), contract=address))
    return address
