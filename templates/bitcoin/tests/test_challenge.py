from decimal import Decimal

from chainpit.bitcoin import memo_script
from embit import script
from embit.descriptor import Descriptor
from embit.transaction import Transaction, TransactionInput, TransactionOutput


def test_initial_state(challenge):
    assert not challenge.is_solved()


def send_payment(challenge, memo):
    # Regtest's first receiving address belongs to index zero of the player descriptor.
    wallet = Descriptor.from_string(challenge.player.key).derive(0)
    published = challenge.state["published"]
    txid = published["Funding transaction"]
    index = int(published["Output index"])
    coin = challenge.client("gettxout", [txid, index])
    assert coin["scriptPubKey"]["hex"] == wallet.script_pubkey().data.hex()
    sats = int(Decimal(str(coin["value"])) * 100_000_000)
    amount, fee = 1_000_000, 1000
    outputs = [
        TransactionOutput(amount, script.address_to_scriptpubkey(challenge.target))
    ]
    if memo:
        outputs.append(TransactionOutput(0, script.Script(memo_script(memo.encode()))))
    change = sats - amount - fee
    assert change >= 0, "Fund the player with at least 0.01001 BTC"
    if change >= 300:
        outputs.append(TransactionOutput(change, wallet.script_pubkey()))

    tx = Transaction(vin=[TransactionInput(bytes.fromhex(txid), index)], vout=outputs)
    key = wallet.key.private_key
    pubkey = key.get_public_key()
    digest = tx.sighash_segwit(0, script.p2pkh(pubkey), sats)
    signature = key.sign(digest).serialize() + b"\x01"
    tx.vin[0].witness = script.Witness([signature, pubkey.sec()])
    challenge.client("sendrawtransaction", [tx.serialize().hex()])


def test_missing_memo(challenge):
    send_payment(challenge, None)
    assert not challenge.is_solved()


def finish(challenge):
    send_payment(challenge, challenge.state["published"]["Memo"])


def test_completion(challenge):
    finish(challenge)
    assert challenge.is_solved()
