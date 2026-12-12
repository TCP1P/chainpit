"""Signed pallet-contracts calls over the HTTP endpoint."""

import time
from pathlib import Path
from typing import Any

from substrateinterface import Keypair, SubstrateInterface
from substrateinterface.utils.ss58 import ss58_decode

from ._wasm import contract_code
from .context import Account, Context, Receipt


def _send(
    client: SubstrateInterface,
    account: Account,
    method: str,
    args: dict[str, Any],
    value: int,
    gas: tuple[int, int],
) -> Any:
    call = client.compose_call(
        "Contracts",
        method,
        {
            "value": value,
            "gas_limit": {"ref_time": gas[0], "proof_size": gas[1]},
            "storage_deposit_limit": None,
            **args,
        },
    )
    signer = Keypair.create_from_seed(account.key)
    extrinsic = client.create_signed_extrinsic(call=call, keypair=signer)
    height = client.get_block_number(client.get_chain_head()) + 1
    tx = client.submit_extrinsic(extrinsic)
    # The HTTP gateway has no subscriptions. Check each new block for this exact extrinsic.
    until = time.monotonic() + 30
    while time.monotonic() < until:
        head = client.get_block_number(client.get_chain_head())
        while height <= head:
            block = client.get_block_hash(height)
            body = client.rpc_request("chain_getBlock", [block])["result"]["block"]
            if str(extrinsic.data) in body["extrinsics"]:
                receipt = client.retrieve_extrinsic_by_hash(block, tx.extrinsic_hash)
                if not receipt.is_success:
                    raise RuntimeError(f"Contracts.{method} failed: {receipt.error_message}")
                return receipt
            height += 1
        time.sleep(0.4)
    raise TimeoutError(f"Contracts.{method} was not included within 30 seconds")


def deploy_contract(
    ctx: Context,
    data: bytes,
    *,
    path: str | None = None,
    salt: bytes = b"",
    value: int = 0,
    gas: tuple[int, int] = (100_000_000_000, 1_000_000),
) -> str:
    """Instantiate a Wasm contract using the supplied constructor bytes."""
    artifact = Path(path or ctx.config["challenge"]["artifacts"][0])
    code = contract_code(artifact.read_bytes())
    receipt = _send(
        ctx.client,
        ctx.deployer,
        "instantiate_with_code",
        {"code": "0x" + code.hex(), "data": "0x" + data.hex(), "salt": "0x" + salt.hex()},
        value,
        gas,
    )
    for event in receipt.triggered_events:
        fields = event.value
        if fields["module_id"] == "Contracts" and fields["event_id"] == "Instantiated":
            address = str(fields["attributes"]["contract"])
            ctx.record_receipt(Receipt("deploy", receipt.extrinsic_hash, contract=address))
            return address
    raise RuntimeError("Deployment did not emit Contracts.Instantiated")


def call(
    client: SubstrateInterface,
    sender: Account,
    address: str,
    data: bytes,
    *,
    value: int = 0,
    gas: tuple[int, int] = (100_000_000_000, 1_000_000),
) -> str:
    """Sign a contract call and wait for block inclusion."""
    receipt = _send(
        client, sender, "call", {"dest": address, "data": "0x" + data.hex()}, value, gas
    )
    return str(receipt.extrinsic_hash)


def storage(ctx: Context, key: bytes, address: str | None = None) -> bytes | None:
    """Read one short storage key through the local runtime API."""
    if len(key) > 63:
        raise ValueError("Expected a storage key up to 63 bytes")
    args = ss58_decode(address or ctx.target) + (bytes([len(key) << 2]) + key).hex()
    raw = bytes.fromhex(ctx.rpc("state_call", ["ContractsApi_get_storage", "0x" + args])[2:])
    # SCALE Result<Option<Vec<u8>>> with a compact byte length.
    if raw == b"\x00\x00":
        return None
    if len(raw) < 3 or not raw.startswith(b"\x00\x01"):
        raise ValueError("Contract storage unavailable")
    width = 1 << (raw[2] & 3)
    payload = raw[2 + width :]
    if (
        width > 4
        or len(raw) < 2 + width
        or int.from_bytes(raw[2 : 2 + width], "little") >> 2 != len(payload)
    ):
        raise ValueError("Invalid contract storage length")
    return payload
