from chainpit.native import Rpc
from chainpit.solana import send
from solders.instruction import AccountMeta, Instruction
from solders.pubkey import Pubkey


def test_initial_state(challenge):
    assert challenge.balance("player") == challenge.allocation()
    assert not challenge.is_solved()


def finish(challenge):
    state = Pubkey.from_string(challenge.state["published"]["State account"])
    program = Pubkey.from_string(challenge.target)
    player = Pubkey.from_string(challenge.player.address)
    accounts = [AccountMeta(state, False, True), AccountMeta(player, True, False)]
    call = Instruction(program, b"\x01", accounts)
    send(Rpc(challenge.state["rpc"]), challenge.player, [call])


def test_completion(challenge):
    finish(challenge)
    assert challenge.is_solved()
