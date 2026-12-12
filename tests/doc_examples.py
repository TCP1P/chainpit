"""Check the CLI names, Python snippets and TOML examples in the docs."""

import ast
import re
import subprocess
import tempfile
from pathlib import Path

cli = Path("target/debug/chainpit").resolve()
help_text = subprocess.check_output([cli, "--help"], text=True)
for path in [Path("README.md"), *Path("docs").glob("*.md")]:
    for lang, body in re.findall(
        r"^\x60{3}(\w+)\n(.*?)^\x60{3}",
        path.read_text(encoding="utf-8"),
        re.MULTILINE | re.DOTALL,
    ):
        if lang == "python":
            ast.parse(body, filename=str(path))
        if lang == "toml":
            with tempfile.TemporaryDirectory() as tmp:
                config = Path(tmp) / "chainpit.toml"
                config.write_text(body)
                subprocess.run(
                    [cli, "config", "--config", config, "--quiet"], check=True
                )
        if lang in ("sh", "bash"):
            for cmd in re.findall(r"^chainpit ([a-z]+)", body, re.MULTILINE):
                assert re.search(rf"^  {cmd}\b", help_text, re.MULTILINE), (path, cmd)
