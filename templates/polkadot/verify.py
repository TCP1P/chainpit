from chainpit import Context
from chainpit.polkadot import storage


def verify(ctx: Context) -> bool:
    return storage(ctx, b"solved") == b"\x01"
