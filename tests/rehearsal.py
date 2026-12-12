"""Rehearse the EVM sample or a trusted challenge in disposable Compose."""

import argparse
import json
import os
import secrets
import tempfile
import tomllib
from pathlib import Path

import requests
from compose import read, run, url
from ingress import ingress
from player import finish, launch, play
from traffic import sustain, workload


def sample_probe(rpc, instance):
    response = requests.post(
        rpc,
        json={"jsonrpc": "2.0", "id": 1, "method": "eth_chainId", "params": []},
        timeout=5,
    )
    response.raise_for_status()
    assert int(response.json()["result"], 16) > 0


def restart(base, compose, server):
    for _ in range(3):
        play(base, 5)
    user, _ = launch(base)
    with user:
        run(*compose, "stop", "challenge")
        assert read("docker", "inspect", "-f", "{{.State.ExitCode}}", server) == "0"
        run(*compose, "start", "challenge")
        url(server)
        status = user.get(base + "/api/status", timeout=10)
        status.raise_for_status()
        assert "instance" not in status.json(), "Session survived service restart"
    play(base, 5)
    print("Restart discarded the active instance and restored full capacity.")


def rehearse(root: Path, args) -> dict:
    name = "rehearsal-" + secrets.token_hex(6)
    image = f"{name}:local"
    project = args.project or root / name
    os.environ.update(
        FLAG=secrets.token_hex(24), PORT="127.0.0.1:", CHAINPIT_HTTPS="true"
    )
    if args.project:
        if not (project / "chainpit.toml").is_file():
            raise SystemExit("Point --project to a directory containing chainpit.toml")
        actions = workload(project / "tests/workload.py")
    else:
        run("chainpit", "new", project, "--chain", "evm")
        if args.soak:
            with (project / "chainpit.toml").open("a") as f:
                f.write(f"\n[instance]\ntimeout = {args.soak}\nmax_instances = 5\n")

    # Keep author image tags, Compose services, ports and .env files out of the drill.
    context = root / "bundle"
    run("chainpit", "build", "--release", "--export", context, cwd=project)
    config = tomllib.loads((context / "chainpit.toml").read_text(encoding="utf-8"))
    if (context / "tests/workload.py").exists():
        raise SystemExit("Remove tests/workload.py from the exported challenge files")
    template = Path(__file__).resolve().parents[1] / "templates/common/compose.yaml"
    manifest = root / "compose.yaml"
    manifest.write_text(template.read_text().replace("__IMAGE__", image))
    limits = root / "limits.json"
    limits.write_text(
        json.dumps(
            {"services": {"challenge": {"cpus": args.cpus, "mem_limit": args.memory}}}
        )
    )
    compose = ["docker", "compose", "-p", name, "-f", manifest, "-f", limits]
    run("docker", "build", "--network", "none", "-t", image, context)
    try:
        run(*compose, "up", "-d", "--pull", "never", "--wait", "--wait-timeout", "60")
        server = read(*compose, "ps", "-q", "challenge")
        url(server)
        with ingress(root, name) as base:
            if not args.project:
                restart(base, compose, server)
                if not args.soak:
                    return {}
                actions = sample_probe, lambda rpc, info: finish(base, info)
            report = sustain(base, server, config, *actions)
            report.update(
                image_id=read("docker", "inspect", "-f", "{{.Image}}", server),
                image_bytes=int(
                    read("docker", "image", "inspect", "-f", "{{.Size}}", image)
                ),
                cpus=args.cpus,
                memory=args.memory,
            )
            return report
    finally:
        run(*compose, "down")
        run("docker", "image", "rm", image)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Rehearsal requires Python assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--soak",
        type=int,
        default=0,
        metavar="SECONDS",
        help="Hold five EVM sample sessions until expiry",
    )
    mode.add_argument(
        "--project",
        type=Path,
        help="Use the project's configured cap, lifetime and tests/workload.py",
    )
    parser.add_argument("--cpus", type=float, default=2)
    parser.add_argument("--memory", default="1g")
    parser.add_argument(
        "--report",
        type=Path,
        help="Write a new JSON report after a successful timed run",
    )
    args = parser.parse_args()
    if args.soak and args.soak < 20:
        parser.error("Allow at least 20 seconds for expiry and refill")
    if args.report and (args.report.exists() or not (args.project or args.soak)):
        parser.error("--report requires a new path and either --project or --soak")
    with tempfile.TemporaryDirectory() as directory:
        result = rehearse(Path(directory), args)
    if result:
        output = json.dumps(result, indent=2)
        print(output)
        if args.report:
            with args.report.open("x", encoding="utf-8") as f:
                f.write(output + "\n")
