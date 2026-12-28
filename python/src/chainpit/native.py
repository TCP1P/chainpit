"""Minimal local JSON-RPC transport for non-EVM adapters."""

import base64
import json
from typing import Any
from urllib.request import ProxyHandler, Request, build_opener


class Rpc:
    def __init__(self, url: str, password: str | None = None):
        self.url = url
        self.headers = {"content-type": "application/json"}
        if password:
            auth = base64.b64encode(f"chainpit:{password}".encode()).decode()
            self.headers["Authorization"] = f"Basic {auth}"

    def __call__(self, method: str, params: Any) -> Any:
        body = json.dumps({"jsonrpc": "2.0", "method": method, "params": params, "id": 1}).encode()
        request = Request(self.url, data=body, headers=self.headers)
        with build_opener(ProxyHandler({})).open(request, timeout=15) as response:
            result = json.load(response)
        if result.get("error"):
            raise RuntimeError(result["error"]["message"])
        return result["result"]


def client_for(chain: str, rpc: Rpc) -> Any:
    """Load only the selected chain's SDK."""
    if chain == "evm":
        from web3 import Web3

        return Web3(Web3.HTTPProvider(rpc.url))
    elif chain == "solana":
        from solana.rpc.async_api import AsyncClient

        return AsyncClient(rpc.url)
    elif chain == "aptos":
        from aptos_sdk.async_client import ClientConfig, RestClient

        # Aptos checks the full gas budget before execution. Reserve at most 0.2 APT.
        config = ClientConfig(max_gas_amount=200_000, gas_unit_price=100)
        return RestClient(rpc.url + "/v1", config)
    elif chain == "starknet":
        from starknet_py.net.full_node_client import FullNodeClient

        return FullNodeClient(node_url=rpc.url)
    elif chain == "polkadot":
        from substrateinterface import SubstrateInterface

        return SubstrateInterface(url=rpc.url)
    else:
        return rpc


def balance(state: dict[str, Any], address: str) -> int:
    """Read a local account's native balance in integer base units."""
    rpc = Rpc(state["rpc"], state.get("auth"))
    chain = state["config"]["chain"]
    if chain == "near":
        result = rpc(
            "query", {"request_type": "view_account", "account_id": address, "finality": "final"}
        )
        return int(result["amount"])
    if chain == "polkadot":
        key = state["storage"] if address == state["target"] else state["account_storage"][address]
        value = rpc("state_getStorage", [key])
        return int.from_bytes(bytes.fromhex(value[2:])[16:32], "little") if value else 0
    if chain == "sui":
        return int(rpc("suix_getBalance", [address])["totalBalance"])
    if chain == "cosmos":
        url = state["balance_url"].rsplit("/", 1)[0] + "/" + address
        with build_opener(ProxyHandler({})).open(url, timeout=5) as response:
            return sum(
                int(i["amount"]) for i in json.load(response)["balances"] if i["denom"] == "stake"
            )
    if chain == "aptos":
        from urllib.error import HTTPError

        try:
            with build_opener(ProxyHandler({})).open(
                f"{state['rpc']}/v1/accounts/{address}/balance/0x1::aptos_coin::AptosCoin",
                timeout=5,
            ) as response:
                return int(json.load(response))
        except HTTPError as e:
            if e.code == 404:
                return 0
            raise
    if chain == "ton":
        return int(rpc("getAddressBalance", {"address": address}))
    if chain == "solana":
        return int(rpc("getBalance", [address])["value"])
    if chain == "bitcoin":
        from decimal import Decimal

        data = rpc("scantxoutset", ["start", [f"addr({address})"]])
        return int(Decimal(str(data["total_amount"])) * 10**8)
    if chain == "starknet":
        call = {**state["call"], "calldata": [address]}
        result = rpc("starknet_call", [call, "latest"])
        return int(result[0], 16) + (int(result[1], 16) << 128)
    raise ValueError(f"Unsupported chain: {chain}")


def solved(state: dict[str, Any]) -> bool:
    chain = state["config"]["chain"]
    address = state["target"]
    if chain == "bitcoin":
        rpc = Rpc(state["rpc"], state.get("auth"))
        return bool(rpc("getreceivedbyaddress", [address, 0]) >= 0.01)
    current = balance(state, address)
    if chain == "starknet":
        return current >= int(state["initial"]) + 10**18
    if chain in {"near", "cosmos"}:
        current -= int(state["allocations"]["deployer"])
    return (
        current
        >= {
            "near": 10**24,
            "cosmos": 1_000_000,
            "polkadot": 10**12,
            "aptos": 1_000_000,
            "solana": 10**9,
            "sui": 10**9,
            "ton": 10**9,
        }[chain]
    )
