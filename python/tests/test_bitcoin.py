import pytest

from chainpit.bitcoin import memo_script, paid_sats


def test_payment_in_satoshis():
    tx = {
        "vout": [
            {"scriptPubKey": {"address": "one"}, "value": 0.00000001},
            {"scriptPubKey": {"address": "one"}, "value": 0.00000002},
            {"scriptPubKey": {"address": "two"}, "value": 1},
            {"scriptPubKey": {"type": "nulldata"}, "value": 0},
        ]
    }
    assert paid_sats(tx, "one") == 3
    assert paid_sats(tx, "other") == 0


def test_memo_length():
    assert memo_script(b"abc") == b"\x6a\x03abc"
    assert memo_script(b"a" * 75)[1] == 75
    for invalid in (b"", b"a" * 76):
        with pytest.raises(ValueError, match="memo"):
            memo_script(invalid)
