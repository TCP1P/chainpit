import asyncio
import json
import logging
import runpy
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, TypeVar

Client = TypeVar("Client")


@dataclass(frozen=True)
class Account:
    address: str
    key: str = field(repr=False)


@dataclass(frozen=True)
class Receipt:
    """Confirmed transaction metadata for local inspection."""

    operation: str
    transaction: str
    block: int | None = None
    gas_used: int | None = None
    contract: str | None = None


class Context:
    """A single development or provisioning instance. Never send this object to players."""

    def __init__(self, state: dict[str, Any]):
        if state.get("protocol") != 1:
            raise ValueError("Chainpit protocol mismatch. Install the matching CLI and SDK.")
        self.state = state
        self.log = logging.getLogger("chainpit")
        self.config: dict[str, Any] = state["config"]
        self.settings: dict[str, Any] = self.config.get("settings", {})
        from .native import Rpc

        self.rpc = Rpc(state["rpc"], state.get("auth"))
        self.client: Any
        if self.config["chain"] == "evm":
            from web3 import Web3

            for entry in [*state["accounts"].values(), *state["contracts"].values()]:
                entry["address"] = Web3.to_checksum_address(entry["address"])
            if "target" in state:
                state["target"] = Web3.to_checksum_address(state["target"])
        self._accounts = {k: Account(**v) for k, v in state["accounts"].items()}
        self.player = self._accounts["player"]
        self.deployer = self._accounts["deployer"]
        self._contracts: dict[str, Any] = {}
        if self.config["chain"] == "evm":
            from web3 import Web3

            self.client = Web3(Web3.HTTPProvider(state["rpc"]))
            for name, entry in state["contracts"].items():
                self._contracts[name] = self.client.eth.contract(**entry)
        elif self.config["chain"] == "solana":
            from solana.rpc.async_api import AsyncClient

            self.client = AsyncClient(state["rpc"])
        elif self.config["chain"] == "aptos":
            from aptos_sdk.async_client import RestClient

            self.client = RestClient(state["rpc"] + "/v1")
        elif self.config["chain"] == "starknet":
            from starknet_py.net.full_node_client import FullNodeClient

            self.client = FullNodeClient(node_url=state["rpc"])
        elif self.config["chain"] == "polkadot":
            from substrateinterface import SubstrateInterface

            self.client = SubstrateInterface(url=state["rpc"])
        else:
            self.client = self.rpc

    def native(self, kind: type[Client]) -> Client:
        """Return the existing native client with a checked type for autocomplete."""
        if not isinstance(self.client, kind):
            raise TypeError(
                f"{self.config['chain']} uses {type(self.client).__name__}, expected {kind.__name__}"
            )
        return self.client

    @staticmethod
    def ether(value: int | str) -> int:
        from web3 import Web3

        return int(Web3.to_wei(value, "ether"))

    def account(self, name: str, balance: str | int | None = None) -> Account:
        """Resolve a named account, or provision a new EVM account during setup."""
        if self.config["chain"] != "evm":
            if balance is not None or name not in self._accounts:
                raise ValueError(
                    f"Set [accounts.{name}] and balance in chainpit.toml before launch"
                )
            return self._accounts[name]
        from .evm import wei

        amount = wei(balance) if balance is not None else None
        if name not in self._accounts:
            wallet = self.client.eth.account.create()
            account = Account(wallet.address, "0x" + bytes(wallet.key).hex())
        else:
            account = self._accounts[name]
        if amount is not None:
            response = self.client.provider.make_request(
                "anvil_setBalance", [account.address, hex(amount)]
            )
            if "error" in response:
                raise RuntimeError(response["error"]["message"])
        if name not in self._accounts:
            self.state["accounts"][name] = asdict(account)
            self._accounts[name] = account
        return account

    def balance(self, account: str | Account) -> int:
        """Read the current balance in native base units."""
        owner = self._accounts[account] if isinstance(account, str) else account
        if self.config["chain"] == "evm":
            return int(self.client.eth.get_balance(owner.address))
        from .native import balance

        return balance(self.state, owner.address)

    def allocation(self, name: str = "player") -> int:
        """Read the configured starting amount in base units, before deployment."""
        return int(self.state["allocations"][name])

    @property
    def target(self) -> str:
        """Return the current challenge target address."""
        return str(self.state["target"])

    def publish(self, name: str, value: str) -> None:
        """Expose a public label and value on the player page."""
        if not name or not isinstance(value, str):
            raise ValueError("publish requires a label and a string value")
        self.state["published"][name] = value

    @property
    def receipts(self) -> tuple[Receipt, ...]:
        """Confirmed setup transactions in submission order."""
        return tuple(Receipt(**item) for item in self.state.get("receipts", []))

    def record_receipt(self, receipt: Receipt) -> None:
        """Add a confirmed transaction from a native client to development diagnostics."""
        self.state.setdefault("receipts", []).append(asdict(receipt))

    def transfer(
        self, recipient: Account | str, amount: int | str, *, sender: Account | None = None
    ) -> Receipt:
        """Send native ETH to an account or address. The deployer pays by default."""
        if self.config["chain"] != "evm":
            raise ValueError("ctx.transfer is EVM-only. Use your chain's native client.")
        from .evm import wei

        sender = sender or self.deployer
        address = recipient.address if isinstance(recipient, Account) else recipient
        eth = self.client.eth
        tx: dict[str, Any] = {
            "from": sender.address,
            "to": self.client.to_checksum_address(address),
            "value": wei(amount),
            "nonce": eth.get_transaction_count(sender.address, "pending"),
            "chainId": eth.chain_id,
            "gasPrice": eth.gas_price,
        }
        tx["gas"] = eth.estimate_gas(tx)
        _, receipt = self._send(tx, sender, "transfer")
        return receipt

    def transact(self, call: Any, sender: Account | None = None, value: int = 0) -> Any:
        """Sign and confirm an EVM call as the player, or a named test account."""
        from web3.exceptions import ContractCustomError

        sender = sender or self.player
        eth = self.client.eth
        try:
            tx = call.build_transaction(
                {
                    "from": sender.address,
                    "value": value,
                    "nonce": eth.get_transaction_count(sender.address, "pending"),
                }
            )
            receipt, _ = self._send(tx, sender, "call")
            return receipt
        except ContractCustomError as exc:
            from .evm import explain_revert

            explain_revert(exc, getattr(call, "contract_abi", None) or call.abi)
            raise

    def _send(self, tx: dict[str, Any], sender: Account, operation: str) -> tuple[Any, Receipt]:
        eth = self.client.eth
        signed = eth.account.sign_transaction(tx, sender.key)
        txid = eth.send_raw_transaction(signed.raw_transaction)
        receipt = eth.wait_for_transaction_receipt(
            txid, timeout=self.config["instance"]["startup_timeout"], poll_latency=0.1
        )
        if not receipt.status:
            raise RuntimeError(f"Transaction {txid.hex()} reverted")
        summary = Receipt(
            "deploy" if receipt.contractAddress else operation,
            self.client.to_hex(txid),
            receipt.blockNumber,
            receipt.gasUsed,
            receipt.contractAddress,
        )
        self.record_receipt(summary)
        self.log.info("Confirmed %s in block %s", txid.hex(), receipt.blockNumber)
        return receipt, summary

    def deploy(self, name: str, *args: Any, alias: str | None = None, value: int = 0) -> Any:
        """Deploy a Foundry artifact with positional constructor arguments."""
        if Path(name).name != name or not name.isidentifier():
            raise ValueError(f"Invalid contract name: {name}")
        matches = list(Path(self.state["out"]).glob(f"*.sol/{name}.json"))
        if len(matches) != 1:
            raise ValueError(f"Expected one compiled artifact for {name}, found {len(matches)}")
        artifact = json.loads(matches[0].read_text(encoding="utf-8"))
        abi = artifact["abi"]
        inputs: list[dict[str, Any]] = next(
            (item["inputs"] for item in abi if item["type"] == "constructor"), []
        )
        if len(args) != len(inputs):
            types = ", ".join(f"{item['type']} {item.get('name', '')}".strip() for item in inputs)
            raise TypeError(
                f"{name}({types}) expects {len(inputs)} arguments, received {len(args)}"
            )
        label = alias or name
        if label in self._contracts:
            raise ValueError(f"Already deployed {label}. Pass alias= for another instance.")
        factory = self.client.eth.contract(abi=abi, bytecode=artifact["bytecode"]["object"])
        receipt = self.transact(factory.constructor(*args), self.deployer, value)
        entry = {"abi": abi, "address": receipt.contractAddress}
        self.state["contracts"][label] = entry
        contract = self.client.eth.contract(**entry)
        self._contracts[label] = contract
        return contract

    def contract(self, name: str) -> Any:
        """Return the native contract object."""
        return self._contracts[name]

    def is_solved(self) -> bool:
        """Evaluate the configured completion condition against this simulator."""
        result = self._completion()
        if asyncio.iscoroutine(result):
            try:
                asyncio.get_running_loop()
            except RuntimeError:
                pass
            else:
                result.close()
                raise RuntimeError("Use await ctx.is_solved_async() inside an async function")
            result = asyncio.run(result)
        return self._checked_result(result)

    async def is_solved_async(self) -> bool:
        """Run an async verifier on the caller's event loop, or use the normal check."""
        result = self._completion()
        if asyncio.iscoroutine(result):
            result = await result
        return self._checked_result(result)

    @staticmethod
    def _checked_result(result: object) -> bool:
        if not isinstance(result, bool):
            raise TypeError("verify(ctx) must return a boolean")
        return result

    def _completion(self) -> Any:
        if script := self.config["challenge"].get("verify"):
            verify = runpy.run_path(script)["verify"]
            return verify(self)
        if self.config["chain"] != "evm":
            from .native import solved

            return solved(self.state)
        selector = self.config["challenge"]["check"].removesuffix("()")
        setup = self.client.eth.contract(
            address=self.state["target"],
            abi=[
                {
                    "name": selector,
                    "type": "function",
                    "inputs": [],
                    "outputs": [{"type": "bool"}],
                    "stateMutability": "view",
                }
            ],
        )
        return bool(getattr(setup.functions, selector)().call())
