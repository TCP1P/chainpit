"""Check a packaged adapter from a browser without a chain-specific wallet."""

import json
import os
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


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
    page = browser.new_page(viewport={"width": 1280, "height": 720})
    page.add_init_script("""Object.defineProperty(navigator, 'clipboard', {
        value: {writeText: async text => {window.copied = text}}
    })""")
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    try:
        page.goto(base)
        launch = page.get_by_role("button", name="Launch instance")
        with page.expect_response(base + "/api/start", timeout=310000) as response:
            launch.click()
        assert response.value.ok, f"{chain} failed to launch"
        instance = response.value.json()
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
                expect(result).to_contain_text("Challenge solved", timeout=20000)
                assert os.environ["FLAG"] in result.inner_text()
                assert page.evaluate(
                    "document.documentElement.scrollWidth <= innerWidth"
                )
            print(chain, "signed completion and flag display passed at both sizes")
        page.get_by_role("button", name="Stop", exact=True).click()
        with page.expect_response(base + "/api/stop", timeout=30000) as stopped:
            page.get_by_role("button", name="Stop instance").click()
        assert stopped.value.ok and stopped.value.json()["stopped"]
        expect(launch).to_be_visible(timeout=30000)
        status = page.request.get(base + "/api/status").json()
        assert "instance" not in status and "stage" not in status
        expect(page.locator("#fields")).to_be_empty()
        expect(page.locator("#result")).to_be_empty()
        assert not errors, f"{chain} browser reported an error"
        print(chain, "desktop and mobile RPC, restore and stop passed")
    finally:
        page.close()


if __name__ == "__main__":
    with sync_playwright() as driver:
        browser = driver.chromium.launch()
        try:
            check(browser, sys.argv[1].rstrip("/"), *sys.argv[2:])
        finally:
            browser.close()
