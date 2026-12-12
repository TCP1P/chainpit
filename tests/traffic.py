"""Run trusted organizer workloads against disposable player endpoints."""

import math
import os
import runpy
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from compose import read
from player import flag, launch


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


def workload(path: Path):
    if not path.is_file():
        raise SystemExit(
            f"Add {path} with probe(rpc, instance) and complete(rpc, instance)."
        )
    actions = runpy.run_path(str(path))
    for name in ("probe", "complete"):
        if not callable(actions.get(name)):
            raise SystemExit(f"Define {name}(rpc, instance) in {path}")
    return actions["probe"], actions["complete"]


def percentile(counts: Counter) -> float:
    """Nearest-rank p95 in tenths of a millisecond, without storing every read."""
    target = math.ceil(0.95 * counts.total())
    for latency, count in sorted(counts.items()):
        target -= count
        if target <= 0:
            return latency / 10
    raise ValueError("No successful reads")


def perform(action, base, info):
    # RPC paths and third-party exceptions may contain private player data.
    try:
        result = action(base + info["rpc"], info)
    except Exception as exc:  # noqa: BLE001 - sanitize errors from arbitrary clients
        raise RuntimeError(
            f"{action.__name__} failed ({type(exc).__name__}). Check the workload locally."
        ) from None
    if result is not None:
        raise ValueError("Workload functions must validate the result and return None")


def sustain(base: str, server: str, config: dict, probe, complete) -> dict:
    settings = config["instance"]
    cap, duration = settings["max_instances"], settings["timeout"]
    samples = Counter()

    def start(_):
        return launch(base, timeout=settings["startup_timeout"] + 15)

    def verify(user, solved):
        result = flag(base, user, timeout=settings["verify_timeout"] + 10)
        expected = os.environ["FLAG"] if solved else None
        assert result == {"solved": solved, "flag": expected}, (
            "Unexpected completion state"
        )

    def poll(pair):
        start = time.monotonic()
        perform(probe, base, pair[1])
        return round((time.monotonic() - start) * 10000)

    def solve(pair):
        user, info = pair
        perform(complete, base, info)
        verify(user, True)

    def stop(pair):
        user, _ = pair
        with user:
            user.post(base + "/api/stop", json={}, timeout=30).raise_for_status()

    def processes():
        rows = read("docker", "top", server, "-eo", "pid,comm").splitlines()[1:]
        return {line.split()[0] for line in rows if line.split()[1] != "chainpit"}

    baseline = processes()
    report = {
        "chain": config["chain"],
        "players": cap,
        "seconds": duration,
        "idle": resources(server),
    }
    single = start(0)
    verify(single[0], False)
    report["one"] = resources(server)
    stop(single)

    with ThreadPoolExecutor(max_workers=cap) as pool:

        def fill():
            sessions = list(pool.map(start, range(cap)))
            ids = {info["rpc"] for _, info in sessions}
            assert len(ids) == cap
            assert len({info["player"]["address"] for _, info in sessions}) == cap
            list(pool.map(lambda pair: verify(pair[0], False), sessions))
            return sessions, ids

        begin = time.monotonic()
        sessions, ids = fill()
        ready = time.monotonic()
        report["startup_seconds"] = round(ready - begin, 3)
        report["loaded"] = resources(server)
        print(f"{cap} players active over HTTPS for {duration}s", flush=True)
        # Earlier launches can expire before the last player. Budget for that skew.
        cutoff = begin + duration - 2
        if ready >= cutoff:
            raise RuntimeError(
                "Lifetime too short to fill all slots. Review startup time and cap."
            )
        solved = False
        while time.monotonic() < cutoff:
            samples.update(pool.map(poll, sessions))
            if not solved and time.monotonic() >= (ready + cutoff) / 2:
                list(pool.map(solve, sessions))
                solved = True
            time.sleep(1)
        assert solved, "Lifetime ended before all players could complete"
        time.sleep(max(0, ready + duration + 2 - time.monotonic()))
        for user, _ in sessions:
            with user:
                status = user.get(base + "/api/status", timeout=5)
                status.raise_for_status()
                assert "instance" not in status.json(), "Expired session retained"
        assert not processes() - baseline, "Simulator processes remained after expiry"
        report["expired"] = resources(server)
        refill = time.monotonic()
        fresh, new_ids = fill()
        report["refill_seconds"] = round(time.monotonic() - refill, 3)
        assert ids.isdisjoint(new_ids), "Expired RPC endpoint reused"
        list(pool.map(solve, fresh))
        cleanup = time.monotonic()
        list(pool.map(stop, fresh))
        report["cleanup_seconds"] = round(time.monotonic() - cleanup, 3)
        assert not processes() - baseline, "Simulator processes remained after stop"
    assert read("docker", "inspect", "-f", "{{.RestartCount}}", server) == "0"
    return dict(
        report,
        rpc_reads=samples.total(),
        rpc_p95_ms=percentile(samples),
        failed_reads=0,
        slots_recovered=cap,
    )
