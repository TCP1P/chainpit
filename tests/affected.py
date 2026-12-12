"""Select integration jobs for CI. Shared changes exercise every adapter."""

import json
import os
import subprocess
from pathlib import Path

all_chains = {
    d.name for d in Path("templates").iterdir() if d.is_dir() and d.name != "common"
}
base = os.getenv("BASE", "")
selected: set[str] = set()
if len(base) != 40 or not base.strip("0"):
    selected = all_chains
else:
    files = subprocess.check_output(
        ["git", "diff", "--name-only", base, "HEAD"], text=True
    )
    for line in files.splitlines():
        parts = Path(line).parts
        if line.endswith(".md") or parts[0] == "docs":
            continue
        if parts[0] == "templates" and parts[1] in all_chains:
            selected.add(parts[1])
        elif line == "crates/adapters/evm.rs":
            selected.add("evm")
        elif line.startswith("crates/adapters/ton/"):
            selected.add("ton")
        else:
            selected = all_chains
            break
print("chains=" + json.dumps(sorted(selected)))
