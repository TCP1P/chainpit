"""Embedded only in the author CLI."""

import code
import json
import logging
import sys
from pathlib import Path

from chainpit import Context

logging.basicConfig(level=logging.INFO, format="%(message)s")
ctx = Context(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
code.interact(
    "Chainpit development shell · ctx, player, client",
    local={"ctx": ctx, "player": ctx.player, "client": ctx.client},
)
