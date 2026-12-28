"""Import, validate and package an edited project inside an offline checks image."""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def reject_unfinished(source: Path) -> None:
    """A passing pytest assertion alone must never authorize a release."""
    (source / "tests/test_challenge.py").write_text(
        "def test_completion(challenge):\n    assert not challenge.is_solved()\n"
    )
    bundle = source.parent / "unfinished"
    result = subprocess.run(
        ["chainpit", "build", "--release", "--export", bundle],
        cwd=source,
        check=False,
        text=True,
        capture_output=True,
        timeout=600,
    )
    assert result.returncode and not bundle.exists()
    assert "The launcher did not verify completion" in result.stderr, result.stderr


def make_workspace(project: Path, source: Path) -> None:
    """Place the renamed contract under a globbed workspace member."""
    root = project / "Cargo.toml"
    package, profile = root.read_text().split("[profile.release]")
    member = project / "contracts/practice"
    shutil.copytree(source / "src", member / "src")
    (member / "Cargo.toml").write_text(package.replace("[workspace]", ""))
    root.write_text(
        '[workspace]\nmembers = ["contracts/*"]\nresolver = "2"\n\n[profile.release]'
        + profile
    )


def package(chain: str, output: Path, root: Path) -> None:
    source = root / "original"
    project = root / "practice"
    subprocess.run(["chainpit", "new", source, "--chain", chain], check=True)
    # Simulate an existing native repository with a different package name.
    cargo = chain in ("near", "cosmos", "polkadot")
    shutil.copytree(
        source,
        project,
        ignore=shutil.ignore_patterns(
            "chainpit.toml",
            ".chainpit.schema.json",
            "compose.yaml",
            *(["src"] if cargo else []),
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
    if cargo:
        make_workspace(project, source)
    reject_unfinished(source)
    (project / "tests/test_receipts.py").write_text(
        "def test_receipts(challenge):\n"
        "    assert challenge.settings['rounds'] == [2, 5]\n"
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

    preview = json.loads(run("init", "--dry-run", "--json"))
    assert not (project / "chainpit.toml").exists()
    assert preview["planned"] == json.loads(run("init", "--yes", "--json"))["created"]
    assert all(p.read_bytes() == contents for p, contents in originals.items())
    with (project / "chainpit.toml").open("a") as file:
        file.write("\n[settings]\nrounds = [2, 5]\n")
        if chain == "cosmos":
            file.write("\n[network]\nblock_time = 1\n")
    config = json.loads(run("config", "--json"))
    assert config["chain"] == chain
    assert config["challenge"]["artifacts"] == artifacts
    if cargo:
        assert config["challenge"]["build"][-2:] == ["--package", "my-practice"]

    (project / "solve.py").write_text("def solve(ctx): pass\n")
    result = json.loads(
        run("build", "--release", "--export", str(output / "context"), "--json")
    )
    assert result["release"] and result["image"] == f"chainpit-{chain}-practice:local"
    for artifact in artifacts:
        assert (output / "context" / artifact).read_bytes() == (
            project / artifact
        ).read_bytes()
    assert not (output / "context/tests").exists()
    assert not (output / "context/solve.py").exists()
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
