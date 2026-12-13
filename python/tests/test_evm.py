import pytest

from chainpit import Context

pytest.importorskip("web3")
from chainpit.evm import wei


@pytest.mark.parametrize(
    ("amount", "expected"),
    [
        (0, 0),
        ("123", 123),
        ("1 wei", 1),
        ("1 finney", 10**15),
        ("1.000000001 GWEI", 10**9 + 1),
        ("  0.25 ETH ", 10**18 // 4),
        ("100000000000.000000000000000001 ether", 10**29 + 1),
    ],
)
def test_exact_wei(amount, expected):
    assert wei(amount) == expected


@pytest.mark.parametrize(
    "amount",
    ["", False, 0.1, -1, 2**256, "0.1 wei", "0.0000000001 gwei", "1 ETH extra", "1 SOL", "1e3"],
)
def test_invalid_amount_does_not_provision_or_send(amount):
    state = {
        "protocol": 1,
        "rpc": "http://localhost",
        "config": {"chain": "evm"},
        "accounts": {
            "player": {"address": "0x" + "11" * 20, "key": "local"},
            "deployer": {"address": "0x" + "22" * 20, "key": "local"},
        },
        "contracts": {},
    }
    ctx = Context(state)
    with pytest.raises(ValueError, match="whole wei"):
        ctx.account("alice", balance=amount)
    assert "alice" not in state["accounts"]
    with pytest.raises(ValueError, match="whole wei"):
        ctx.transfer(ctx.player, amount)
    assert not ctx.receipts
