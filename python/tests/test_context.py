import pytest

from chainpit import Account, Context, Receipt


def test_version():
    with pytest.raises(ValueError, match="protocol"):
        Context({"protocol": 2})


def test_account_repr():
    assert "private" not in repr(Account("0x1", "private"))


def test_receipt_round_trip():
    state = {
        "protocol": 1,
        "rpc": "http://localhost",
        "config": {"chain": "bitcoin"},
        "accounts": {
            "player": {"address": "one", "key": "local"},
            "deployer": {"address": "two", "key": "local"},
        },
        "published": {},
    }
    ctx = Context(state)
    receipt = Receipt("deploy", "tx", contract="three")
    ctx.record_receipt(receipt)
    assert Context(state).receipts == (receipt,)
    assert not state["published"]
