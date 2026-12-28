"""Check a packaged adapter from a browser without a chain-specific wallet."""

import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import TimeoutError as BrowserTimeout
from playwright.sync_api import expect, sync_playwright

PRIVATE_IP = "10.13.41.7"


def launch_instance(page, base, launch):
    """Separate client-side proof delays from slow simulator startup."""
    start = base + "/api/start"
    failures = []

    def failed(request):
        if request.url in (start, base + "/api/status"):
            # Do not include response bodies, URLs or arbitrary browser messages.
            code = re.match(r"net::ERR_[A-Z_]+", request.failure or "")
            failures.append(code[0] if code else "network error")

    page.on("requestfailed", failed)
    try:
        with page.expect_request(start, timeout=45000) as sent:
            launch.click()
        # A network change can interrupt the POST response after acceptance.
        # Require a ready workspace and a live session in either case.
        page.get_by_role("button", name="Test connection").wait_for(timeout=310000)
        expect(page.locator("#notice")).to_be_empty()
        status = page.evaluate("fetch('/api/status').then(r => r.json())")
        instance = status["instance"]
        response = sent.value.response()
        if response is not None:
            assert response.ok and response.json()["rpc"] == instance["rpc"]
        else:
            assert sent.value.failure, "Missing launch response"
            print("Recovered an interrupted launch through session status", failures)
        return instance
    except BrowserTimeout:
        state = page.evaluate("""() => ({
            busy, progress: !document.getElementById('progress').hidden,
            error: !!document.getElementById('notice').textContent,
            launchVisible: !document.getElementById('start').hidden
        })""")
        print("Launch timeout", state, failures, flush=True)
        raise
    finally:
        page.remove_listener("requestfailed", failed)


def submit(instance, server: str, image: str) -> None:
    """Use the matching test image as the wallet for this disposable sample."""
    tests = Path(__file__).resolve().parent
    sample = tests.parent / "templates" / instance["chain"]
    subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "-i",
            "--network",
            f"container:{server}",
            "-v",
            f"{tests}:/testing:ro",
            "-v",
            f"{sample}:/sample:ro",
            "--entrypoint",
            "python",
            image,
            "/testing/lifecycle.py",
            "--submit",
        ],
        input=json.dumps(instance),
        text=True,
        check=True,
        timeout=180,
    )


def check(browser, base: str, chain: str, *wallet: str) -> None:
    secure = PRIVATE_IP not in base
    page = browser.new_page(
        viewport={"width": 1280, "height": 720},
        # The HTTPS rehearsal uses a disposable CA checked by ingress.py.
        ignore_https_errors=base.startswith("https://127.0.0.1:"),
    )
    # Exercise the browser's real copy command on HTTP without touching the OS clipboard.
    page.add_init_script("""
        if (navigator.clipboard) {
            navigator.clipboard.writeText = async text => { window.copied = text };
        }
        document.addEventListener('copy', event => {
            event.preventDefault();
            const text = document.activeElement;
            window.copied = text.value.slice(text.selectionStart, text.selectionEnd);
        });
    """)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    try:
        page.goto(base)
        assert page.evaluate("isSecureContext") == secure
        assert page.evaluate("!!crypto.subtle") == secure
        if not secure:
            assert page.evaluate("!navigator.clipboard")
            challenge = "0123456789abcdef" * 4
            for n in [0, 9, 10, 999, 1000, 123456789]:
                word = page.evaluate("([c, n]) => puzzleHash(c)(n)", [challenge, n])
                digest = hashlib.sha256(f"{challenge}:{n}".encode()).digest()
                assert word == int.from_bytes(digest[:4], "big")
        launch = page.get_by_role("button", name="Launch instance")
        page.get_by_role("button", name="Play with CLI").click()
        assert page.evaluate("window.copied") == f"chainpit play {base}"
        instance = launch_instance(page, base, launch)
        assert instance["chain"] == chain
        for width, height in ((1280, 720), (375, 812)):
            page.set_viewport_size({"width": width, "height": height})
            if width == 375:
                page.reload()
            probe = page.get_by_role("button", name="Test connection")
            expect(probe).to_be_visible()
            body = page.locator("body").inner_text()
            assert instance["player"]["address"] in body
            assert instance["player"]["key"] not in body
            assert instance["target"] in body
            page.get_by_role("button", name="Copy as").click()
            page.get_by_role("button", name="JSON").click()
            exported = json.loads(page.evaluate("window.copied"))
            assert exported["RPC_URL"] == base + instance["rpc"]
            assert exported["CHAIN"] == chain
            assert exported["PLAYER_ADDRESS"] == instance["player"]["address"]
            assert exported["TARGET"] == instance["target"]
            assert "PLAYER_KEY" not in exported
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            with page.expect_response(
                lambda r: r.url.startswith(base + instance["rpc"])
            ) as read:
                probe.click()
            assert read.value.ok
            expect(page.locator("#probe-result")).to_contain_text("Connected in")
        page.get_by_role("button", name="Check completion").click()
        expect(page.locator("#result")).to_contain_text("Unsolved", timeout=20000)
        if wallet:
            submit(instance, *wallet)
            for width, height in ((375, 812), (1280, 720)):
                page.set_viewport_size({"width": width, "height": height})
                if width == 1280:
                    page.reload()
                page.get_by_role("button", name="Check completion").click()
                result = page.locator("#result")
                page.get_by_text("Challenge solved").wait_for(timeout=20000)
                assert os.environ["FLAG"] in result.inner_text()
                page.get_by_role("button", name="Copy Flag", exact=True).click()
                assert page.evaluate("window.copied") == os.environ["FLAG"]
                assert page.locator("body > textarea").count() == 0
                assert page.evaluate(
                    "document.documentElement.scrollWidth <= innerWidth"
                )
            print(chain, "signed completion and flag display passed at both sizes")
        page.get_by_role("button", name="Stop", exact=True).click()
        with page.expect_response(base + "/api/stop", timeout=30000) as stopped:
            page.get_by_role("button", name="Stop instance").click()
        assert stopped.value.ok and stopped.value.json()["stopped"]
        expect(launch).to_be_visible(timeout=30000)
        status = page.evaluate("fetch('/api/status').then(r => r.json())")
        assert "instance" not in status and "stage" not in status
        expect(page.locator("#fields")).to_be_empty()
        expect(page.locator("#result")).to_be_empty()
        assert not errors, f"{chain} browser reported an error"
        print(chain, base, "launch, RPC, restore, copy and stop passed")
    finally:
        page.close()


if __name__ == "__main__":
    with sync_playwright() as driver:
        # Resolve only inside this browser. Keep a genuine insecure origin
        # without publishing a test service to the LAN.
        browser = driver.chromium.launch(
            channel=os.getenv("CHAINPIT_TEST_BROWSER"),
            args=[
                f"--host-resolver-rules=MAP {PRIVATE_IP} 127.0.0.1",
                "--no-proxy-server",
            ],
        )
        try:
            base = sys.argv[1].rstrip("/")
            check(browser, base, *sys.argv[2:])
            if base.startswith("http://127.0.0.1:"):
                check(browser, base.replace("127.0.0.1", PRIVATE_IP), *sys.argv[2:])
        finally:
            browser.close()
