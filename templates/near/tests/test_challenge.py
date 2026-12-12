from chainpit.near import Near


def test_initial_state(challenge):
    assert challenge.balance("player") == challenge.allocation()
    assert not challenge.is_solved()


def test_transfer_does_not_finish(challenge):
    Near(challenge.client).transfer(challenge.player, challenge.target, 10**24)
    assert not challenge.is_solved()


def finish(challenge):
    Near(challenge.client).call(challenge.player, challenge.target, "finish")


def test_completion(challenge):
    finish(challenge)
    assert challenge.is_solved()
