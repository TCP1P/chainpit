"""Shared Docker helpers for disposable test projects."""

import json
import subprocess
import time
from urllib.request import urlopen


def run(*args, **kw):
    subprocess.run(args, check=True, **kw)


def read(*args):
    return subprocess.check_output(args, text=True).strip()


def check_packaging(compose):
    """The generated service publishes only the production launcher."""
    services = json.loads(read(*compose, "config", "--format", "json"))["services"]
    assert set(services) == {"challenge"}, "Expected one challenge service"
    service = services["challenge"]
    assert service.get("network_mode") != "host", "Use the Compose network"
    assert service.get("entrypoint") is None and service.get("command") is None, (
        "Keep the runtime entrypoint"
    )
    ports = [(p["target"], p["protocol"]) for p in service.get("ports", [])]
    assert ports == [(8080, "tcp")], "Publish only the launcher's TCP port"
    config = json.loads(read("docker", "image", "inspect", service["image"]))[0][
        "Config"
    ]
    assert config["Entrypoint"] == ["chainpit", "serve"] and not config.get("Cmd"), (
        "Expected the production launcher"
    )
    assert set(config.get("ExposedPorts", {})) == {"8080/tcp"}, (
        "The runtime should advertise only the launcher port"
    )


def processes(server: str) -> set[str]:
    """Track simulator processes independently of the launcher and health probes."""
    rows = read("docker", "top", server, "-eo", "pid,comm").splitlines()[1:]
    return {line.split()[0] for line in rows if line.split()[1] != "chainpit"}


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
