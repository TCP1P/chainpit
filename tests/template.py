"""Use an installed CLI in CI or the local Cargo build via just."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ["PATH"] = str(ROOT / "target/debug") + os.pathsep + os.environ["PATH"]
os.environ["CHAINPIT_PYTHON"] = sys.executable
cli = shutil.which("chainpit")
if not cli:
    sys.exit("Run cargo build first.")
chain = sys.argv[1]
if chain == "author":
    sys.exit(subprocess.call([sys.executable, "-m", "pytest", "-q", "tests/author.py"]))
chains = (
    [c["chain"] for c in json.loads(subprocess.check_output([cli, "chains", "--json"]))]
    if chain == "all"
    else [chain]
)
for name in chains:
    with tempfile.TemporaryDirectory() as folder:
        project = Path(folder) / name
        subprocess.run([cli, "new", str(project), "--chain", name], check=True)
        for command in sys.argv[2:] or ["check", "test"]:
            subprocess.run([cli, command], cwd=project, check=True)
