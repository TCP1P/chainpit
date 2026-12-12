"""Run the documented migration with an installed CLI, SDK and Foundry."""

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path


def import_counter(root: Path) -> None:
    def run(*args):
        return subprocess.check_output(args, cwd=root, text=True, timeout=180)

    originals = {
        "foundry.toml": '[profile.default]\nsrc = "contracts"\nsolc_version = "0.8.28"\n',
        "contracts/Counter.sol": (
            "// SPDX-License-Identifier: MIT\npragma solidity ^0.8.24;\n"
            "contract Counter {\n"
            "    uint256 public number;\n"
            "    function setNumber(uint256 n) external { number = n; }\n"
            "}\n"
        ),
        "test/Counter.t.sol": (
            "// SPDX-License-Identifier: MIT\npragma solidity ^0.8.24;\n"
            'import {Counter} from "../contracts/Counter.sol";\n'
            "contract CounterTest {\n"
            "    function testZero() public { require(new Counter().number() == 0); }\n"
            "}\n"
        ),
    }
    for name, body in originals.items():
        path = root / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(body)
    run("forge", "test")
    plan = json.loads(run("chainpit", "init", "--dry-run", "--json"))
    assert plan["chain"] == "evm" and not (root / "chainpit.toml").exists()
    assert (
        plan["planned"]
        == json.loads(run("chainpit", "init", "--yes", "--json"))["created"]
    )
    with (root / "chainpit.toml").open("a") as file:
        file.write('\n[challenge]\ncontract = "Counter"\n')
    docs = Path(__file__).resolve().parents[1] / "docs/challenges.md"
    examples = re.findall(
        r"^```python\n# (.+?)\n(.*?)^```",
        docs.read_text(encoding="utf-8"),
        re.MULTILINE | re.DOTALL,
    )
    assert [name for name, _ in examples] == [
        "deploy.py",
        "verify.py",
        "tests/test_counter.py",
        "tests/workload.py",
    ]
    for name, contents in examples:
        path = root / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(contents)
    result = json.loads(
        run("chainpit", "build", "--release", "--export", "bundle", "--json")
    )
    assert (
        result["release"] and (root / "bundle/out/Counter.sol/Counter.json").is_file()
    )
    assert not (root / "bundle/out/Counter.t.sol").exists()
    assert not (root / "bundle/tests").exists()
    assert all((root / name).read_text() == body for name, body in originals.items())
    run("forge", "test")
    print(
        "Imported Counter, preserved the Forge project and verified the documented release."
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        import_counter(root)
        if "--rehearse" in sys.argv:
            with (root / "chainpit.toml").open("a") as file:
                file.write("\n[instance]\nmax_instances = 2\ntimeout = 25\n")
            report = root / "report.json"
            subprocess.run(
                [
                    sys.executable,
                    Path(__file__).with_name("rehearsal.py"),
                    "--project",
                    root,
                    "--report",
                    report,
                ],
                check=True,
            )
            result = json.loads(report.read_text())
            assert result["players"] == result["slots_recovered"] == 2
            assert result["seconds"] == 25 and result["rpc_reads"] > 0
            assert result["failed_reads"] == 0
