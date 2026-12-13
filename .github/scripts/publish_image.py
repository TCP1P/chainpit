"""Publish a verified local image and compare its ID after a registry pull."""

import subprocess
import sys
import time


def docker(*args: str) -> str:
    return subprocess.check_output(
        ["docker", *args], stderr=subprocess.STDOUT, text=True
    ).strip()


def pull_or_publish(image: str, run) -> None:
    try:
        run("pull", image)
    except subprocess.CalledProcessError as error:
        # A login or network error cannot establish that a tag is free.
        message = error.output.lower()
        if "manifest unknown" not in message and f"{image}: not found" not in message:
            raise
        run("push", image)
        run("pull", image)


def publish(image: str, run=docker, pause=time.sleep) -> None:
    inspect = ("image", "inspect", "--format", "{{.Id}}", image)
    expected = run(*inspect)
    for attempt, delay in enumerate((0, 10, 30), start=1):
        if delay:
            pause(delay)
        try:
            pull_or_publish(image, run)
            if run(*inspect) != expected:
                raise ValueError(f"{image} differs from the verified image")
            return
        except subprocess.CalledProcessError as error:
            if attempt == 3:
                raise SystemExit(
                    f"Could not verify {image} after three attempts\n{error.output}"
                ) from error


if __name__ == "__main__":
    publish(sys.argv[1])
