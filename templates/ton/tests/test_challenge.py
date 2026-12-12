import json
import subprocess
from pathlib import Path


def test_initial_state(challenge):
    assert not challenge.is_solved()
    assert [r.operation for r in challenge.receipts] == ["deploy"]


def finish(challenge):
    boc = subprocess.check_output(
        ["node", str(Path(__file__).with_name("transfer.cjs"))],
        input=json.dumps({"key": challenge.player.key, "target": challenge.target}),
        text=True,
    )
    challenge.client("sendBoc", {"boc": boc})
    result = challenge.client(
        "runGetMethod",
        {"address": challenge.target, "method": "is_solved", "stack": []},
    )
    assert result["stack"] == [["num", "-0x1"]]


def test_completion(challenge):
    finish(challenge)
    assert challenge.is_solved()
