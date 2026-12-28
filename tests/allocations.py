"""Check named balances via the SDK against each offline simulator."""

import json
import re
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
if chain == "aptos":
    # Both publishing and solving must fit the smaller allocation.
    roles.append("deployer")


def check_transfers(project: Path) -> None:
    """Run the commented examples exactly as shipped, including a normal solve."""
    script = project / "deploy.py"
    example = (project / "original.py").read_text()
    # Keep the numbered instructions and uncomment the code underneath.
    script.write_text(re.sub(r"^    # (?!\d+\. )", "    ", example, flags=re.MULTILINE))
    if chain == "evm":
        setup = project / "src/Setup.sol"
        setup.write_text(
            setup.read_text().replace("// function deposit", "function deposit")
        )
        checks = """
    deploy, transfer, deposit = challenge.receipts
    assert [deploy.operation, transfer.operation, deposit.operation] == ["deploy", "transfer", "call"]
    eth = challenge.client.eth
    payment = eth.get_transaction(transfer.transaction)
    assert payment["from"] == challenge.deployer.address
    assert payment["to"] == alice.address
    assert payment.value == challenge.ether("0.5")
    receipt = eth.get_transaction_receipt(deposit.transaction)
    assert receipt["from"] == alice.address and receipt.to == challenge.target
    assert eth.get_balance(challenge.target) == challenge.ether("0.25")
    fee = receipt.gasUsed * receipt.effectiveGasPrice
    assert challenge.balance(alice) == challenge.ether("2.25") - fee
    before = challenge.balance(alice)
    payout = challenge.transfer(challenge.player.address, "1 gwei", sender=alice)
    assert payout == challenge.receipts[-1]
    receipt = eth.get_transaction_receipt(payout.transaction)
    assert receipt["from"] == alice.address and receipt.to == challenge.player.address
    assert challenge.balance("player") == challenge.allocation() + 10**9
    assert challenge.balance(alice) == before - 10**9 - receipt.gasUsed * receipt.effectiveGasPrice
    assert challenge.balance(challenge.account("bob", balance=123)) == 123
    assert challenge.balance(challenge.account("bob", balance="0.1 ETH")) == 10**17
"""
    else:
        checks = """
    assert challenge.receipts[0].operation == "transfer"
    assert challenge.balance(alice) == challenge.allocation("alice") + 500_000_000
"""
    (project / "tests/test_payments.py").write_text(
        """def test_payments(challenge):
    alice = challenge.account("alice")
    assert challenge.state["published"]["Alice"] == alice.address
    assert challenge.balance("player") == challenge.allocation()
    assert not challenge.is_solved()
"""
        + checks
    )
    subprocess.run(["chainpit", "test"], cwd=project, check=True)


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
    if chain in ("evm", "solana"):
        check_transfers(project)
    elif chain == "aptos":
        subprocess.run(["chainpit", "test"], cwd=project, check=True)
