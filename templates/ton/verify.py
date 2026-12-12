from chainpit import Context
from chainpit.ton import get_int


def verify(ctx: Context) -> bool:
    return get_int(ctx, "is_solved") == -1
