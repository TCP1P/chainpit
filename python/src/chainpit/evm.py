"""Exact amounts and diagnostics for author-side EVM transactions."""

import re
from typing import Any

from eth_abi import decode
from eth_abi.exceptions import DecodingError
from eth_utils import collapse_if_tuple, function_signature_to_4byte_selector
from eth_utils.units import units
from web3.exceptions import ContractCustomError


def wei(amount: int | str) -> int:
    """Parse the EVM units accepted in chainpit.toml without rounding."""
    if isinstance(amount, str):
        match = re.fullmatch(r"([0-9]+)(?:\.([0-9]*))?(?:\s+([a-z]+))?", amount.strip().lower())
        if match:
            whole, fraction, unit = match.groups("")
            # Retain Web3 denominations and accept the manifest's ETH alias.
            multiplier = units.get("ether" if unit == "eth" else unit or "wei")
            if multiplier is not None and len(fraction) <= multiplier.adjusted():
                amount = int(whole + fraction.ljust(multiplier.adjusted(), "0"))
    if type(amount) is not int or not 0 <= amount < 2**256:
        raise ValueError("Use nonnegative whole wei or an exact amount like '0.5 ETH' or '2 gwei'")
    return amount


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
