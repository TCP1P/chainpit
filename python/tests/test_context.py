import asyncio

import pytest

from chainpit import Account, Context, Receipt, bridge


def test_worker_rejects_author_modes(monkeypatch):
    monkeypatch.setattr("sys.argv", ["bridge", "shell", "unused.json"])
    with pytest.raises(SystemExit, match="Expected deploy or verify"):
        bridge.main()


def test_version():
    with pytest.raises(ValueError, match="protocol"):
        Context({"protocol": 2})


def test_account_repr():
    assert "private" not in repr(Account("0x1", "private"))


@pytest.fixture
def state():
    return {
        "protocol": 1,
        "rpc": "http://localhost",
        "config": {"chain": "bitcoin"},
        "accounts": {
            "player": {"address": "one", "key": "local"},
            "deployer": {"address": "two", "key": "local"},
        },
        "published": {},
    }


def test_receipt_round_trip(state):
    ctx = Context(state)
    receipt = Receipt("deploy", "tx", contract="three")
    ctx.record_receipt(receipt)
    assert Context(state).receipts == (receipt,)
    assert not state["published"]


def test_non_evm_transfer(state):
    ctx = Context(state)
    with pytest.raises(ValueError, match="EVM-only"):
        ctx.transfer(ctx.player, 1)


@pytest.mark.parametrize("prefix", ["", "async "])
def test_custom_completion(state, tmp_path, prefix):
    script = tmp_path / "verify.py"
    state["config"]["challenge"] = {"verify": str(script)}
    ctx = Context(state)
    script.write_text(f"{prefix}def verify(ctx): return False")
    assert ctx.is_solved() is False

    async def check():
        assert await ctx.is_solved_async() is False
        if prefix:
            with pytest.raises(RuntimeError, match="await ctx.is_solved_async"):
                ctx.is_solved()
        script.write_text(f"{prefix}def verify(ctx): return 'false'")
        with pytest.raises(TypeError, match="boolean"):
            await ctx.is_solved_async()

    asyncio.run(check())
