"""Rehearse repeated EVM launches and a restart on a disposable Compose service."""

import argparse
import json
import math
import os
import secrets
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from compose import read, run, url
from ingress import ingress
from player import finish, flag, launch, play


def resources(server: str) -> dict:
    """Measure the challenge container, excluding the proxy and test clients."""
    files = [
        "/sys/fs/cgroup/" + f for f in ("cpu.stat", "memory.peak", "memory.current")
    ]
    data = read("docker", "exec", server, "cat", *files).splitlines()
    return {
        "cpu_us": int(dict(line.split() for line in data[:-2])["usage_usec"]),
        "peak_bytes": int(data[-2]),
        "memory_bytes": int(data[-1]),
        "writable_bytes": int(
            read("docker", "inspect", "--size", "-f", "{{.SizeRw}}", server)
        ),
    }


def sustain(base: str, server: str, duration: int) -> None:
    """Keep each player active until just before normal expiry, then refill."""

    def poll(pair):
        user, info = pair
        start = time.monotonic()
        response = user.post(
            base + info["rpc"],
            json={"jsonrpc": "2.0", "id": 1, "method": "eth_chainId", "params": []},
            timeout=5,
        )
        assert int(response.json()["result"], 16) > 0
        return (time.monotonic() - start) * 1000

    samples = []
    before = resources(server)
    with ThreadPoolExecutor(max_workers=5) as pool:
        sessions = list(pool.map(launch, [base] * 5))
        assert all(duration - 5 <= info["ttl"] <= duration for _, info in sessions)
        start = time.monotonic()
        print(f"Five players active over HTTPS for {duration}s")
        loaded = resources(server)
        solved = False
        while time.monotonic() - start < duration - 5:
            samples.extend(pool.map(poll, sessions))
            if not solved and time.monotonic() - start >= duration / 2:
                list(pool.map(lambda pair: finish(base, pair[1]), sessions))
                for user, _ in sessions:
                    assert flag(base, user)["flag"] == os.environ["FLAG"]
                solved = True
            time.sleep(1)
        assert solved
        time.sleep(max(0, start + duration + 2 - time.monotonic()))
        for user, _ in sessions:
            with user:
                status = user.get(base + "/api/status", timeout=5)
                status.raise_for_status()
                assert "instance" not in status.json()
        assert "anvil" not in read("docker", "top", server, "-eo", "pid,comm").split()
        after = resources(server)
        print(json.dumps({"before": before, "loaded": loaded, "expired": after}))
        p95 = sorted(samples)[math.ceil(0.95 * len(samples)) - 1]
        print(
            f"{len(samples)} RPC reads, p95 {p95:.1f} ms. Expiry cleaned up five nodes."
        )
        play(base, 5)


def rehearse(root: Path, duration: int) -> None:
    name = "rehearsal-" + secrets.token_hex(6)
    project = root / name
    image = f"chainpit-evm-{name}:local"
    limits = root / "limits.json"
    limits.write_text(
        json.dumps({"services": {"challenge": {"cpus": 2, "mem_limit": "1g"}}})
    )
    compose = [
        "docker",
        "compose",
        "-p",
        name,
        "-f",
        project / "compose.yaml",
        "-f",
        limits,
    ]
    os.environ.update(
        FLAG=secrets.token_hex(24), PORT="127.0.0.1:", CHAINPIT_HTTPS="true"
    )
    subprocess.run(["chainpit", "new", project, "--chain", "evm"], check=True)
    if duration:
        with (project / "chainpit.toml").open("a") as f:
            f.write(f"\n[instance]\ntimeout = {duration}\nmax_instances = 5\n")
    subprocess.run(["chainpit", "build", "--release"], cwd=project, check=True)
    try:
        subprocess.run([*compose, "up", "-d", "--pull", "never"], check=True)
        server = read(*compose, "ps", "-q", "challenge")
        url(server)
        with ingress(root, name) as base:
            for _ in range(3):
                play(base, 5)
            user, _ = launch(base)
            with user:
                run(*compose, "stop", "challenge")
                assert (
                    read("docker", "inspect", "-f", "{{.State.ExitCode}}", server)
                    == "0"
                )
                run(*compose, "start", "challenge")
                url(server)
                status = user.get(base + "/api/status", timeout=10)
                status.raise_for_status()
                assert "instance" not in status.json(), (
                    "Session survived service restart"
                )
            play(base, 5)
            print("Restart discarded the active instance and restored full capacity.")
            if duration:
                sustain(base, server, duration)
    finally:
        subprocess.run([*compose, "down"], check=True)
        subprocess.run(["docker", "image", "rm", image], check=True)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Rehearsal requires Python assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--soak", type=int, default=0, metavar="SECONDS")
    args = parser.parse_args()
    if args.soak and args.soak < 20:
        parser.error("Allow at least 20 seconds for expiry and refill")
    with tempfile.TemporaryDirectory() as directory:
        rehearse(Path(directory), args.soak)
