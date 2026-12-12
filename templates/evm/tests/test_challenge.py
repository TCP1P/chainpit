def test_initial_state(challenge):
    assert not challenge.is_solved()


def test_player_balance(challenge):
    assert challenge.balance("player") == challenge.allocation()


def test_completion(challenge):
    setup = challenge.contract("Setup")
    challenge.transact(setup.functions.finish())
    assert challenge.is_solved()
