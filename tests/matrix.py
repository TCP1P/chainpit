"""Run the same offline adapter and Compose checks locally and on GitHub."""

import argparse
import json
import os
import re
import secrets
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

from compose import check_packaging, processes, read, run, url
from measurements import validate
from revision import snapshot


def check_runtime_match(context: Path, runtime: str, chain: str) -> None:
    """Require the runtime launcher and a matching exported context."""
    launcher = [
        "docker",
        "run",
        "--rm",
        "--network",
        "none",
        "--entrypoint",
        "chainpit",
        runtime,
    ]
    version = read(*launcher, "--version")
    assert re.fullmatch(rf"chainpit \d+\.\d+\.\d+ {chain} [a-f0-9]{{64}}", version)
    author = subprocess.run(
        [*launcher, "shell", "--help"],
        check=False,
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert author.returncode and "Runtime-only build" in author.stderr, (
        "The image must use the runtime launcher without the author CLI"
    )
    dockerfile = (context / "Dockerfile").read_text()
    assert version in dockerfile
    stale = dockerfile.replace(version, version[:-64] + "0" * 64)
    result = subprocess.run(
        ["docker", "build", "--network", "none", "-f", "-", context],
        check=False,
        input=stale,
        text=True,
        capture_output=True,
        timeout=120,
    )
    assert result.returncode and "Runtime mismatch" in result.stderr, result.stderr


def check_expiry(bundle, tests, image, chain):
    original = (bundle / "context/chainpit.toml").read_text(encoding="utf-8")
    config = bundle / "short.toml"
    short = re.sub(r"(?m)^timeout = [0-9]+$", "timeout = 20", original)
    short = re.sub(r"(?m)^max_instances = [0-9]+$", "max_instances = 1", short)
    config.write_text(short, encoding="utf-8")
    server = read(
        "docker",
        "run",
        "-d",
        "--rm",
        "-e",
        "FLAG",
        "-p",
        "127.0.0.1::8080",
        "-v",
        f"{config}:/challenge/chainpit.toml:ro",
        image,
    )
    try:
        args = ["--sdk"] if chain == "evm" else []
        run(sys.executable, tests / "expiry.py", url(server), *args)
    finally:
        run("docker", "stop", server)


def browsers(source, bundle, chain, image, client, project):
    # Override only the local tag, keeping the generated service definition.
    override = bundle / "test.json"
    override.write_text(json.dumps({"services": {"challenge": {"image": image}}}))
    compose = [
        "docker",
        "compose",
        "-p",
        project,
        "-f",
        bundle / "compose.yaml",
        "-f",
        override,
    ]
    tests = source / "tests"
    check_packaging(compose)
    try:
        run(*compose, "up", "-d", "--pull", "never", "--wait", "--wait-timeout", "60")
        server = read(*compose, "ps", "-q", "challenge")
        assert (
            read("docker", "inspect", "-f", "{{.State.Health.Status}}", server)
            == "healthy"
        )
        base = url(server)
        baseline = processes(server)
        run(sys.executable, tests / "connection.py", base, chain, server, client)
        assert not processes(server) - baseline, "Simulator remained after browser stop"
        check_expiry(bundle, tests, image, chain)
        if chain == "evm":
            run(sys.executable, tests / "player.py", base)
            run(sys.executable, tests / "browser.py", base)
            from ingress import ingress
            from recovery import check_exit, rollback

            os.environ["CHAINPIT_HTTPS"] = "true"
            try:
                run(
                    *compose,
                    "up",
                    "-d",
                    "--pull",
                    "never",
                    "--wait",
                    "--wait-timeout",
                    "60",
                )
                server = read(*compose, "ps", "-q", "challenge")
                with ingress(bundle, project) as secure:
                    run(
                        sys.executable,
                        tests / "player.py",
                        secure,
                        "--sdk",
                        env=dict(os.environ, SSL_CERT_FILE=str(bundle / "ca.crt")),
                    )
                    run(
                        sys.executable,
                        tests / "connection.py",
                        secure,
                        chain,
                        server,
                        client,
                    )
                    check_exit(secure, server)
                    rollback(bundle, compose, secure, server)
            finally:
                os.environ["CHAINPIT_HTTPS"] = "false"
    finally:
        run(*compose, "down")


def verify(source, work, chain, digest, args):
    project = f"cp-{chain}-{secrets.token_hex(5)}"
    checks, client, runtime, image = [
        f"{project}:{stage}"
        for stage in ("checks", "lifecycle", "runtime", "challenge")
    ]
    for stage, tag in (("checks", checks), ("lifecycle", client), ("runtime", runtime)):
        run(
            "docker",
            "build",
            "--build-arg",
            f"CHAIN={chain}",
            "--target",
            stage,
            "-t",
            tag,
            "-f",
            source / "docker/Dockerfile",
            source,
        )
    runtime_id = read("docker", "image", "inspect", "-f", "{{.Id}}", runtime)
    isolated = ["docker", "run", "--rm", "--network", "none"]
    mounts = ["-v", f"{source / 'tests'}:/testing:ro", "-v", f"{work}:/bundle"]
    python = [*isolated, *mounts, "--entrypoint", "python"]
    print(f"{chain} · offline setup, tests and funding", flush=True)
    run(*isolated, checks, "check")
    run(*isolated, checks, "test")
    run(*python, checks, "/testing/player_mode.py")
    run(*python, checks, "/testing/allocations.py", chain)
    if chain == "solana":
        run(*python, checks, "/testing/solana_fixture.py")
    run(
        *isolated,
        *mounts,
        "--entrypoint",
        "tar",
        checks,
        "-C",
        "/work",
        # Sui writes Move.lock as 0600. The sample runs as UID 65532.
        "--mode=a+rX",
        "--exclude=*/target/*/release/deps",
        "--exclude=*/target/release",
        "--exclude=*/target/*/release/build",
        "-cf",
        "/bundle/sample.tar",
        "sample",
    )
    with tarfile.open(work / "sample.tar") as archive:
        archive.extractall(work, filter="data")
    sample = work / "sample"
    for template in (source / "templates" / chain).rglob("*"):
        if template.is_file():
            relative = template.relative_to(source / "templates" / chain)
            assert (sample / relative).read_bytes() == template.read_bytes(), relative
    player = [
        "--entrypoint",
        "python",
        "-e",
        "FLAG",
        *mounts,
        "-v",
        f"{sample}:/sample:ro",
        client,
        "/testing/lifecycle.py",
    ]
    run(*isolated, *player)
    print(f"{chain} · import, release, offline player and Compose", flush=True)
    run(
        *python,
        "-e",
        f"CHAINPIT_BASE={runtime}",
        checks,
        "/testing/native_project.py",
        chain,
        "/bundle",
    )
    check_runtime_match(work / "context", runtime, chain)
    run("docker", "build", "--network", "none", "-t", image, work / "context")
    server = read(
        "docker", "run", "-d", "--rm", "--network", "none", "-e", "FLAG", image
    )
    try:
        run(
            "docker",
            "run",
            "--rm",
            "--network",
            f"container:{server}",
            *player,
            "--running",
        )
    finally:
        run("docker", "stop", server)
    browsers(source, work, chain, image, client, project)
    size = int(read("docker", "image", "inspect", "-f", "{{.Size}}", image))
    report = {
        "chain": chain,
        "source_sha256": digest,
        "commit": os.getenv("GITHUB_SHA"),
        "runtime_id": runtime_id,
        "runtime_tag": runtime,
        "image_bytes": size,
        "runtime_bytes": int(
            read("docker", "image", "inspect", "-f", "{{.Size}}", runtime)
        ),
        "verified": True,
        "benchmarked": args.bench,
    }
    if args.bench:
        memory = "9g" if chain == "aptos" else "3g"
        script = "chainpit bench --json"
        if chain in ("aptos", "sui"):
            script = (
                r'printf "\n[instance]\nmax_instances = 5\n" >> chainpit.toml && '
                + script
            )
        data = json.loads(
            read(
                *isolated,
                "--memory",
                memory,
                "--cpus",
                "2",
                "-e",
                f"CHAINPIT_IMAGE_BYTES={size}",
                "--entrypoint",
                "sh",
                checks,
                "-ec",
                script,
            )
        )
        validate(data)
        assert data["chain"] == chain and data["image_bytes"] == size
        report["measurements"] = data
    assert read("docker", "image", "inspect", "-f", "{{.Id}}", runtime) == runtime_id
    if args.save:
        run("docker", "image", "save", "--output", work / "runtime.tar", runtime)
    (work / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(f"{chain} · passed · {work / 'report.json'}", flush=True)


def main():
    if not __debug__:
        sys.exit("Matrix checks require Python assertions")
    chains = sorted(
        p.name for p in Path("templates").iterdir() if p.is_dir() and p.name != "common"
    )
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("chain", choices=["all", *chains], default="all", nargs="?")
    parser.add_argument(
        "--bench", action="store_true", help="Include 0/1/5 measurements"
    )
    parser.add_argument("--save", action="store_true", help="Export the tested runtime")
    parser.add_argument("--output", type=Path, default=Path("target/verification"))
    args = parser.parse_args()
    os.environ.update(
        FLAG="CHAINPIT{local_matrix}",
        PORT="127.0.0.1:",
        PYTHONDONTWRITEBYTECODE="1",
        CHAINPIT_HTTPS="false",
    )
    args.output.mkdir(exist_ok=True, parents=True)
    root = Path(tempfile.mkdtemp(prefix="run-", dir=args.output)).resolve()
    source = root / "source"
    digest = snapshot(source)
    print(f"Source {digest} · {root}", flush=True)
    for chain in chains if args.chain == "all" else [args.chain]:
        work = root / chain
        work.mkdir()
        verify(source, work, chain, digest, args)


if __name__ == "__main__":
    main()
