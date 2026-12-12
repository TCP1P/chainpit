"""Shared Docker helpers for disposable test projects."""

import subprocess
import time
from urllib.request import urlopen


def run(*args, **kw):
    subprocess.run(args, check=True, **kw)


def read(*args):
    return subprocess.check_output(args, text=True).strip()


def url(server):
    endpoint = "http://" + read("docker", "port", server, "8080/tcp")
    for _ in range(60):
        try:
            with urlopen(endpoint + "/health", timeout=2) as response:
                if response.status == 200:
                    return endpoint
        except OSError:
            time.sleep(0.5)
    raise TimeoutError("Challenge did not become ready within 30 seconds")
