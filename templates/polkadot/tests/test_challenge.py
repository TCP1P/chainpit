from chainpit.polkadot import call, storage


def test_initial_state(challenge):
    assert storage(challenge, b"solved") == b"\x00"
    assert not challenge.is_solved()


def finish(challenge):
    call(challenge.client, challenge.player, challenge.target, b"\x01")


def test_completion(challenge):
    finish(challenge)
    assert challenge.is_solved()
