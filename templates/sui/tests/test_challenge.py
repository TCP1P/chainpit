import json
import subprocess
import tempfile
from pathlib import Path


def test_initial_state(challenge):
    assert not challenge.is_solved()


def finish(challenge):
    # Build a standalone client using the player's exported key.
    with tempfile.TemporaryDirectory() as home:
        keystore = Path(home) / "sui.keystore"
        keystore.write_text(json.dumps([challenge.player.key]))
        config = Path(home) / "client.yaml"
        config.write_text(
            json.dumps(
                {
                    "keystore": {"File": str(keystore)},
                    "envs": [{"alias": "chainpit", "rpc": challenge.state["rpc"]}],
                    "active_env": "chainpit",
                    "active_address": challenge.player.address,
                }
            )
        )
        subprocess.run(
            [
                "sui",
                "client",
                "--client.config",
                str(config),
                "call",
                "--package",
                challenge.target,
                "--module",
                "practice",
                "--function",
                "finish",
                "--args",
                challenge.state["published"]["Challenge object"],
                "--gas-budget",
                "10000000",
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )


def test_completion(challenge):
    finish(challenge)
    assert challenge.is_solved()
