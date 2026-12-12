import subprocess
import tempfile

from chainpit.cosmos import CosmWasm


def test_initial_state(challenge):
    assert challenge.balance("player") == challenge.allocation()
    assert not challenge.is_solved()


def test_transfer_does_not_finish(challenge):
    CosmWasm.from_context(challenge, "player").transfer(challenge.target, 1_000_000)
    assert not challenge.is_solved()


def finish(challenge):
    with tempfile.TemporaryDirectory() as home:
        subprocess.run(
            [
                "wasmd",
                "keys",
                "add",
                "player",
                "--recover",
                "--home",
                home,
                "--keyring-backend",
                "test",
            ],
            input=challenge.player.key + "\n",
            text=True,
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        client = CosmWasm(challenge.state["rpc"], home, "player")
        client.execute(challenge.target, {"finish": {}})


def test_completion(challenge):
    finish(challenge)
    assert challenge.is_solved()
