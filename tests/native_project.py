"""Import, validate and package an edited project inside an offline checks image."""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def package(chain: str, output: Path, root: Path) -> None:
    source = root / "original"
    project = root / "practice"
    subprocess.run(["chainpit", "new", source, "--chain", chain], check=True)
    # Simulate an existing native repository with a different package name.
    shutil.copytree(
        source,
        project,
        ignore=shutil.ignore_patterns(
            "chainpit.toml", ".chainpit.schema.json", "compose.yaml"
        ),
    )
    if chain == "evm":
        manifest = project / "foundry.toml"
        with manifest.open("a") as file:
            file.write("\noptimizer = true\noptimizer_runs = 300\n")
        expected = ["deploy"]
        artifacts = []
    elif chain == "aptos":
        manifest = project / "Move.toml"
        manifest.write_text(
            manifest.read_text().replace("AptosChallenge", "AptosPractice")
        )
        expected = ["publish"]
        artifacts = []
    elif chain == "ton":
        expected = ["deploy"]
        artifacts = ["build/Challenge.boc"]
    elif chain == "bitcoin":
        # Use an existing regtest repository. The launcher owns node settings.
        manifest = project / "bitcoin.conf"
        manifest.write_text("regtest=1\n")
        expected = ["fund"]
        artifacts = []
    elif chain == "solana":
        manifest = project / "Cargo.toml"
        renamed = "my-practice"
        expected = ["deploy", "finalize", "initialize"]
        artifacts = ["target/sbpf-solana-solana/release/my_practice.so"]
    elif chain == "starknet":
        manifest = project / "Scarb.toml"
        renamed = "my_practice"
        expected = ["declare", "deploy"]
        artifacts = [
            f"target/dev/my_practice_Challenge.{kind}.json"
            for kind in ("contract_class", "compiled_contract_class")
        ]
    elif chain == "sui":
        manifest = project / "Move.toml"
        renamed = "my_practice"
        expected = ["publish", "transfer"]
        artifacts = ["build/my_practice/bytecode_modules/practice.mv"]
    else:
        manifest = project / "Cargo.toml"
        renamed = "my-practice"
        expected = ["store", "instantiate"] if chain == "cosmos" else ["deploy"]
        artifacts = ["target/wasm32-unknown-unknown/release/my_practice.wasm"]
    if chain not in ("bitcoin", "ton", "evm", "aptos"):
        manifest.write_text(manifest.read_text().replace('"challenge"', f'"{renamed}"'))
    (project / "tests/test_receipts.py").write_text(
        "def test_receipts(challenge):\n"
        f"    assert [r.operation for r in challenge.receipts] == {expected!r}\n"
        "    if challenge.config['chain'] == 'bitcoin':\n"
        "        assert challenge.receipts[0].transaction == challenge.state['published']['Funding transaction']\n"
        "    else:\n"
        "        assert any(r.contract == challenge.target for r in challenge.receipts)\n"
        "    assert all(r.transaction for r in challenge.receipts)\n"
    )
    originals = {p: p.read_bytes() for p in project.rglob("*") if p.is_file()}

    def run(*args):
        return subprocess.check_output(
            ["chainpit", *args], cwd=project, text=True, timeout=600
        )

    run("init", "--yes")
    assert all(p.read_bytes() == contents for p, contents in originals.items())
    config = json.loads(run("config", "--json"))
    assert config["chain"] == chain
    assert config["challenge"]["artifacts"] == artifacts
    if chain == "cosmos":
        with (project / "chainpit.toml").open("a") as file:
            file.write("\n[network]\nblock_time = 1\n")

    result = json.loads(
        run("build", "--release", "--export", str(output / "context"), "--json")
    )
    assert result["release"] and result["image"] == f"chainpit-{chain}-practice:local"
    for artifact in artifacts:
        assert (output / "context" / artifact).read_bytes() == (
            project / artifact
        ).read_bytes()
    assert not (output / "context/tests").exists()
    assert not (output / "context/src").exists()
    if chain == "aptos":
        # The CLI compiles Move with the per-instance publisher address.
        for rel in ["Move.toml", "sources/challenge.move"]:
            assert (output / "context" / rel).read_bytes() == originals[project / rel]
    else:
        assert not (output / "context/sources").exists()
    if chain == "evm":
        setup = json.loads((output / "context/out/Setup.sol/Setup.json").read_text())
        assert setup["abi"] and setup["bytecode"]["object"]
    assert not (output / "context/contracts").exists()
    assert not (output / "context/build.cjs").exists()
    assert not (output / "context/bitcoin.conf").exists()
    shutil.copyfile(project / "compose.yaml", output / "compose.yaml")
    print(chain, "preserved native source, deployed and exported a verified release")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        package(sys.argv[1], Path(sys.argv[2]).resolve(), Path(temp))
