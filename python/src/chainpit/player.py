"""Public player context. No provisioning or author data is required."""

import json
import logging
import os
import tempfile
from collections.abc import Mapping
from decimal import Decimal
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING, Any, Self
from urllib.parse import urlsplit

from .context import Account
from .native import Rpc, balance, client_for

if TYPE_CHECKING:
    from .challenge import Challenge

CHAINS = (
    "evm",
    "solana",
    "starknet",
    "bitcoin",
    "sui",
    "aptos",
    "ton",
    "cosmos",
    "polkadot",
    "near",
)


class Player:
    """An assigned challenge account and public endpoint. Never use real wallet keys."""

    def __init__(
        self,
        chain: str,
        rpc: str,
        address: str,
        target: str,
        *,
        key: str = "",
        published: dict[str, str] | None = None,
        chain_id: int | None = None,
        challenge: "Challenge | None" = None,
    ):
        if chain not in CHAINS:
            raise ValueError("Unknown chain. Run chainpit chains.")
        url = urlsplit(rpc)
        if url.scheme not in ("http", "https") or not url.hostname or url.username is not None:
            raise ValueError("Expected an HTTP(S) player RPC endpoint")
        if not all(isinstance(v, str) and v for v in (address, target)) or not isinstance(key, str):
            raise ValueError("Expected a player address and target")
        if published is not None and not isinstance(published, dict):
            raise ValueError("PUBLISHED_JSON must be an object")
        self.chain = chain
        self.chain_id = chain_id
        self.player = Account(address, key)
        self.target = target
        self.published = published or {}
        self.rpc = Rpc(rpc)
        self.state = {"rpc": rpc, "published": self.published}
        self.log = logging.getLogger("chainpit.player")
        self._challenge = challenge

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Self:
        """Load Copy as JSON or environment variables. The test key is optional."""
        data = os.environ if env is None else env
        try:
            return cls(
                data["CHAIN"],
                data["RPC_URL"],
                data["PLAYER_ADDRESS"],
                data["TARGET"],
                key=data.get("PLAYER_KEY", ""),
                published=json.loads(data.get("PUBLISHED_JSON", "{}")),
                chain_id=int(data["CHAIN_ID"]) if data.get("CHAIN_ID") else None,
            )
        except KeyError as e:
            raise ValueError(f"Missing {e.args[0]}. Use Copy as JSON or Bash.") from None

    @cached_property
    def client(self) -> Any:
        """Load the native client on first use, falling back to public JSON-RPC."""
        try:
            return client_for(self.chain, self.rpc)
        except ImportError as e:
            raise ImportError(
                f'Install the client with pip install "chainpit[{self.chain}]"'
            ) from e

    def balance(self) -> int:
        """Public native balance in base units. Bitcoin reports the sample funding output."""
        address = self.player.address
        if self.chain == "evm":
            return int(self.rpc("eth_getBalance", [address, "latest"]), 16)
        if self.chain == "bitcoin":
            coin = self.rpc(
                "gettxout",
                [self.published["Funding transaction"], int(self.published["Output index"])],
            )
            return int(Decimal(str(coin["value"])) * 10**8) if coin else 0
        if self.chain == "polkadot":
            return int(self.client.query("System", "Account", [address]).value["data"]["free"])
        if self.chain == "cosmos":
            from .cosmos import CosmWasm

            with tempfile.TemporaryDirectory() as home:
                data = CosmWasm(self.rpc.url, home, "player")._run(
                    "query", "bank", "balances", address
                )
            return sum(int(c["amount"]) for c in data["balances"] if c["denom"] == "stake")
        state: dict[str, Any] = {"config": {"chain": self.chain}, "rpc": self.rpc.url}
        if self.chain == "starknet":
            state["call"] = {
                "contract_address": "0x04718f5a0fc34cc1af16a1cdee98ffb20c31f5cd61d6ab07201858f4287c938d",
                "entry_point_selector": "0x2e4263afad30923c891518314c3c95dbe830a16874e8abc5777a9a20b54c76e",
            }
        return balance(state, address)

    def contract(self, abi: str | Path | list[dict[str, Any]], address: str | None = None) -> Any:
        """Bind an EVM ABI, abi/Name.json or Foundry artifact to the target."""
        if self.chain != "evm":
            raise ValueError("Use ctx.client for non-EVM contracts")
        if isinstance(abi, (str, Path)):
            path = Path(abi)
            if not path.suffix:
                path = Path("abi") / f"{abi}.json"
                if not path.exists():
                    path = Path("out") / f"{abi}.sol" / f"{abi}.json"
            data = json.loads(path.read_text(encoding="utf-8"))
            abi = data["abi"] if isinstance(data, dict) else data
        return self.client.eth.contract(
            address=self.client.to_checksum_address(address or self.target), abi=abi
        )

    def transact(self, call: Any, value: int = 0) -> Any:
        """Sign an EVM contract call locally using the assigned disposable player."""
        if self.chain != "evm" or not self.player.key:
            raise ValueError("An EVM test key is required to sign")
        eth = self.client.eth
        sender = eth.account.from_key(self.player.key)
        if sender.address.lower() != self.player.address.lower():
            raise ValueError("Test key does not match the assigned account")
        chain_id = eth.chain_id
        if self.chain_id is not None and chain_id != self.chain_id:
            raise ValueError("Wrong chain ID. Reconnect to this challenge.")
        tx = call.build_transaction(
            {
                "from": sender.address,
                "value": value,
                "chainId": chain_id,
                "nonce": eth.get_transaction_count(sender.address, "pending"),
            }
        )
        signed = sender.sign_transaction(tx)
        receipt = eth.wait_for_transaction_receipt(eth.send_raw_transaction(signed.raw_transaction))
        if not receipt.status:
            raise RuntimeError("Player transaction reverted")
        return receipt

    def is_solved(self) -> bool:
        """Check this session's completion through the official launcher."""
        if self._challenge is None:
            raise RuntimeError("Manual connection. Check completion in your browser.")
        return self._challenge.is_solved()
