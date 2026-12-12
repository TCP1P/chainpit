"""Temporary loopback HTTPS ingress for the Compose rehearsal."""

import os
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path

import requests
from compose import read, run

CADDY = "caddy@sha256:003a97808e781aa9f7e75cc2f43d34d461099031faf5e20faefb9f61126836f0"


@contextmanager
def ingress(root: Path, project: str):
    config = root / "Caddyfile"
    config.write_text(
        "{\n admin off\n auto_https disable_redirects\n default_sni 127.0.0.1\n}\n"
        "https://127.0.0.1 {\n tls internal\n reverse_proxy challenge:8080\n}\n"
    )
    proxy = read(
        "docker",
        "run",
        "--rm",
        "-d",
        "--network",
        project + "_default",
        "-p",
        "127.0.0.1::443",
        "-v",
        f"{config}:/etc/caddy/Caddyfile:ro",
        CADDY,
    )
    original = os.environ.get("REQUESTS_CA_BUNDLE")
    try:
        base = "https://" + read("docker", "port", proxy, "443/tcp")
        ca = root / "ca.crt"
        last_error = None
        for _ in range(40):
            try:
                if not ca.exists():
                    run(
                        "docker",
                        "cp",
                        f"{proxy}:/data/caddy/pki/authorities/local/root.crt",
                        ca,
                        stderr=subprocess.DEVNULL,
                    )
                    os.environ["REQUESTS_CA_BUNDLE"] = str(ca)
                response = requests.get(base + "/health", timeout=2)
                response.raise_for_status()
                if response.text == "ready":
                    break
            except (requests.RequestException, subprocess.CalledProcessError) as exc:
                last_error = exc
            time.sleep(0.25)
        else:
            raise TimeoutError("Could not verify HTTPS readiness") from last_error
        yield base
    finally:
        if original is None:
            os.environ.pop("REQUESTS_CA_BUNDLE", None)
        else:
            os.environ["REQUESTS_CA_BUNDLE"] = original
        run("docker", "stop", proxy)
