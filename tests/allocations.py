"""Check named balances via the SDK against each offline simulator."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

amounts = {
    "evm": ("3.5 ether", 35 * 10**17),
    "aptos": ("0.25 APT", 25_000_000),
    "solana": ("3.25 SOL", 3_250_000_000),
    "starknet": ("7.25 STRK", 725 * 10**16),
    "bitcoin": ("0.125 BTC", 12_500_000),
    "ton": ("3.25 TON", 3_250_000_000),
    "near": ("4.25 NEAR", 425 * 10**22),
    "polkadot": ("3000000000000 planck", 3_000_000_000_000),
    "cosmos": ("2500000 stake", 2_500_000),
    "sui": ("3.5 SUI", 3_500_000_000),
}
chain = sys.argv[1]
amount, expected = amounts[chain]
roles = ["player"] if chain in ("bitcoin", "ton") else ["player", "alice"]

with tempfile.TemporaryDirectory() as temp:
    project = Path(temp) / "funding"
    subprocess.run(["chainpit", "new", project, "--chain", chain], check=True)
    with (project / "chainpit.toml").open("a") as config:
        for role in roles:
            config.write(f"\n[accounts.{role}]\nbalance = {json.dumps(amount)}\n")
    deploy = project / "deploy.py"
    if deploy.exists():
        (project / "original.py").write_text(deploy.read_text())
    deploy.write_text(
        "def deploy(ctx):\n"
        f"    for name in {roles!r}:\n"
        "        actual = ctx.balance(ctx.account(name))\n"
        f"        if actual != {expected} or actual != ctx.allocation(name):\n"
        "            raise ValueError(f'Unexpected balance for {name} = {actual}')\n"
        + (
            "    from original import deploy\n    return deploy(ctx)\n"
            if deploy.exists()
            else "    return ctx.target\n"
        )
    )
    subprocess.run(["chainpit", "check"], cwd=project, check=True)
