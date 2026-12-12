"""Diagnostics for author-side EVM transactions."""

from typing import Any

from eth_abi import decode
from eth_abi.exceptions import DecodingError
from eth_utils import collapse_if_tuple, function_signature_to_4byte_selector
from web3.exceptions import ContractCustomError


def explain_revert(error: ContractCustomError, abi: list[dict[str, Any]]) -> None:
    """Attach a Solidity error to a native exception when the ABI describes it."""
    data = error.data
    if not isinstance(data, str) or not data.startswith("0x"):
        return
    for item in abi:
        if item["type"] != "error":
            continue
        inputs = item["inputs"]
        types = [collapse_if_tuple(arg) for arg in inputs]
        signature = f"{item['name']}({','.join(types)})"
        if data[2:10] != function_signature_to_4byte_selector(signature).hex():
            continue
        try:
            values = decode(types, bytes.fromhex(data[10:]))
        except (ValueError, DecodingError, OverflowError):
            return
        args = ", ".join(
            f"{arg['name']}={value!r}" if arg.get("name") else repr(value)
            for arg, value in zip(inputs, values, strict=True)
        )
        error.add_note(f"Contract reverted with {item['name']}({args})")
        return
