"""Native genesis preparation. The launcher starts the engine after this process exits."""

import base64
import hashlib
import json
import re
import secrets
import subprocess
import sys
from pathlib import Path
from typing import Any


def allocations() -> dict[str, int]:
    data = json.loads(Path("allocations.json").read_text())
    return {name: int(value) for name, value in data.items()}


def command(*args: str) -> str:
    return subprocess.check_output([sys.argv[2], *args], text=True, stderr=subprocess.PIPE).strip()


def near() -> dict[str, Any]:
    from base58 import b58encode
    from nacl.signing import SigningKey

    command("--home", ".", "init", "--fast")
    file = Path("genesis.json")
    genesis = json.loads(file.read_text())
    accounts = {}
    funding = allocations()
    for role, amount in funding.items():
        name = secrets.token_hex(6) + ".test.near"
        sk = SigningKey.generate()
        pk = bytes(sk.verify_key)
        accounts[role] = {"address": name, "key": "ed25519:" + b58encode(bytes(sk) + pk).decode()}
        genesis["records"].extend(
            [
                {
                    "Account": {
                        "account_id": name,
                        "account": {
                            "amount": str(amount),
                            "locked": "0",
                            "code_hash": "1" * 32,
                            "storage_usage": 0,
                            "version": "V1",
                        },
                    }
                },
                {
                    "AccessKey": {
                        "account_id": name,
                        "public_key": "ed25519:" + b58encode(pk).decode(),
                        "access_key": {"nonce": 0, "permission": "FullAccess"},
                    }
                },
            ]
        )
    genesis["total_supply"] = str(int(genesis["total_supply"]) + sum(funding.values()))
    file.write_text(json.dumps(genesis))
    return {
        "accounts": accounts,
        "target": accounts["deployer"]["address"],
        "published": {},
    }


def cosmos() -> dict[str, Any]:
    command("init", "local", "--chain-id", "chainpit-1", "--home", ".")
    if len(sys.argv) == 4:
        path = Path("config/config.toml")
        config, count = re.subn(
            r"(?m)^timeout_commit\s*=.*$",
            f'timeout_commit = "{int(sys.argv[3])}s"',
            path.read_text(),
        )
        if count != 1:
            raise ValueError("Expected one CometBFT timeout_commit setting")
        path.write_text(config)
    accounts = {}
    for role, amount in allocations().items():
        data = json.loads(
            command(
                "keys", "add", role, "--output", "json", "--keyring-backend", "test", "--home", "."
            )
        )
        accounts[role] = {"address": data["address"], "key": data["mnemonic"]}
        if role == "deployer":
            amount += 100_000_000  # Validator self-delegation, outside the spendable allocation.
        command("genesis", "add-genesis-account", data["address"], f"{amount}stake", "--home", ".")
    command(
        "genesis",
        "gentx",
        "deployer",
        "100000000stake",
        "--chain-id",
        "chainpit-1",
        "--keyring-backend",
        "test",
        "--home",
        ".",
    )
    command("genesis", "collect-gentxs", "--home", ".")
    return {
        "accounts": accounts,
        "target": accounts["deployer"]["address"],
        "published": {"Chain": "chainpit-1"},
    }


def polkadot() -> dict[str, Any]:
    from substrateinterface import Keypair

    spec = json.loads(command("build-spec", "--dev", "--disable-default-bootnode"))
    spec.update(relay_chain="rococo-local", para_id=1000)
    patch = spec["genesis"]["runtimeGenesis"]["patch"]
    funding = allocations()
    players = {name: Keypair.create_from_seed("0x" + secrets.token_hex(32)) for name in funding}
    target = Keypair.create_from_seed("0x" + secrets.token_hex(32))
    patch["balances"]["balances"] = [
        [players[name].ss58_address, value] for name, value in funding.items() if value
    ]
    if "sudo" in patch:
        patch["sudo"]["key"] = players["deployer"].ss58_address
    Path("spec.json").write_text(json.dumps(spec))

    def storage_key(key: bytes) -> str:
        return (
            "0x26aa394eea5630e07c48ae0c9558cef7b99d880ec681799c0cf30e8886371da9"
            + hashlib.blake2b(key, digest_size=16).hexdigest()
            + key.hex()
        )

    accounts = {
        role: {"address": pair.ss58_address, "key": "0x" + pair.seed_hex.hex()}
        for role, pair in players.items()
    }
    return {
        "accounts": accounts,
        "target": target.ss58_address,
        "storage": storage_key(bytes(target.public_key)),
        "account_storage": {
            pair.ss58_address: storage_key(bytes(pair.public_key)) for pair in players.values()
        },
        "published": {"Goal": "Send 1000000000000 base units to the target."},
    }


def _sui_metrics(network: Path) -> None:
    # Genesis probes a free port but releases it before the validator starts.
    # Let the kernel allocate it at bind time instead.
    config, count = re.subn(
        r"(?m)^( +metrics-address:) .+$", r'\1 "127.0.0.1:0"', network.read_text()
    )
    if count != 1:
        raise ValueError("Expected one Sui validator metrics address in network.yaml")
    network.write_text(config)


def sui() -> dict[str, Any]:
    from nacl.signing import SigningKey

    folder = Path("network").resolve()
    folder.mkdir()
    genesis = Path("genesis.yaml").resolve()
    command(
        "genesis",
        "--working-dir",
        str(folder),
        "--committee-size",
        "1",
        "--write-config",
        str(genesis),
    )
    accounts = {}
    entries = []
    for role, value in allocations().items():
        private = SigningKey.generate()
        pk = bytes(private.verify_key)
        key = base64.b64encode(b"\x00" + bytes(private)).decode()
        address = "0x" + hashlib.blake2b(b"\x00" + pk, digest_size=32).hexdigest()
        accounts[role] = {"address": address, "key": key}
        entries.append(f'  - address: "{address}"\n    gas_amounts: [{value}]\n')
    # Leave one generated address so the CLI initializes client.yaml.
    entries.append("  - gas_amounts: [1000000000]\n")
    config, count = re.subn(
        r"(?m)^accounts:\n(?:  [^\n]*\n)+", "accounts:\n" + "".join(entries), genesis.read_text()
    )
    if count != 1:
        raise ValueError("Unsupported Sui genesis config, expected one accounts section")
    genesis.write_text(config)
    command("genesis", "--working-dir", str(folder), "--from-config", str(genesis))
    _sui_metrics(folder / "network.yaml")
    keystore = folder / "sui.keystore"
    keys = json.loads(keystore.read_text())
    keystore.write_text(json.dumps(keys + [a["key"] for a in accounts.values()]))
    return {
        "accounts": accounts,
        "target": "0x" + secrets.token_hex(32),
        "published": {"Goal": "Send 1 SUI to the target."},
    }


if __name__ == "__main__":
    try:
        setup = {"near": near, "cosmos": cosmos, "sui": sui, "polkadot": polkadot}[sys.argv[1]]()
    except subprocess.CalledProcessError as error:
        sys.exit(error.stderr[-1200:])
    Path("setup.json").write_text(json.dumps(setup))
