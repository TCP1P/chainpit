"""CI browser journey against a disposable generated EVM challenge."""

import os
import sys

from player import finish
from playwright.sync_api import expect, sync_playwright


def exercise(browser, base, width, height):
    page = browser.new_page(viewport={"width": width, "height": height})
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))

    def button(name):
        return page.get_by_role("button", name=name, exact=True)

    def layout():
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

    try:
        page.goto(base)
        launch = button("Launch instance →")
        expect(launch).to_be_visible()
        layout()
        with page.expect_response(base + "/api/start", timeout=120000) as started:
            launch.click()
        info = started.value.json()
        check = button("Check completion")
        expect(check).to_be_visible()
        initial = page.locator("#remaining").inner_text()
        expect(page.locator("#remaining")).not_to_have_text(initial, timeout=3000)
        layout()
        assert check.bounding_box()["y"] < height
        expect(button("Copy Test key")).to_be_visible()
        assert info["player"]["key"] not in page.locator("body").inner_text()
        probe = button("Test connection")
        feedback = page.locator("#probe-result")
        page.context.set_offline(True)
        probe.click()
        expect(feedback).to_contain_text("Endpoint unavailable")
        page.context.set_offline(False)
        probe.click()
        expect(feedback).to_contain_text("Connected in")
        page.reload()
        expect(feedback).to_be_empty()
        expect(check).to_be_visible()
        assert info["player"]["address"] in page.locator("body").inner_text()
        check.click()
        expect(page.get_by_text("Unsolved.", exact=False)).to_be_visible()
        button("Restart").click()
        button("Cancel").click()
        finish(base, info)
        check.click()
        expect(page.get_by_text("Challenge solved", exact=False)).to_be_visible()
        assert os.environ["FLAG"] in page.locator("body").inner_text()
        button("Restart").click()
        with page.expect_response(base + "/api/start", timeout=120000) as new:
            button("Restart instance").click()
        assert new.value.json()["rpc"] != info["rpc"]
        expect(check).to_be_visible()
        assert os.environ["FLAG"] not in page.locator("body").inner_text()
        button("Stop").click()
        button("Stop instance").click()
        expect(launch).to_be_visible()
        assert not errors, "Browser reported a JavaScript error"
        print(f"Player flow passed at {width}x{height}")
    finally:
        page.close()


def exercise_reconnect(browser, base):
    page = browser.new_page(viewport={"width": 375, "height": 812})
    launch = page.get_by_role("button", name="Launch instance", exact=False)
    try:
        page.goto(base)
        expect(launch).to_be_visible()
        page.context.set_offline(True)
        launch.click()
        retry = page.get_by_role("button", name="Retry connection")
        expect(retry).to_be_visible()
        page.context.set_offline(False)
        retry.click()
        expect(launch).to_be_visible()

        # A fast simulator can finish before the first progress poll.
        def accepted(response):
            if response.url != base + "/api/status":
                return False
            status = response.json()
            return bool(status.get("stage") or status.get("instance"))

        with page.expect_response(
            accepted,
            timeout=30000,
        ):
            launch.click()
        page.reload()
        expect(page.locator("#verify")).to_be_visible(timeout=90000)
        page.get_by_role("button", name="Stop", exact=True).click()
        page.get_by_role("button", name="Stop instance", exact=True).click()
        expect(launch).to_be_visible()
        print("Offline retry and launch restoration passed")
    finally:
        page.close()


def exercise_ended(browser, base):
    """Stopping in a second tab also clears the first tab's stale workspace."""
    context = browser.new_context()
    first = context.new_page()
    try:
        first.goto(base)
        first.locator("#start").click()
        expect(first.locator("#verify")).to_be_visible(timeout=90000)
        other = context.new_page()
        other.goto(base)
        other.get_by_role("button", name="Stop", exact=True).click()
        other.get_by_role("button", name="Stop instance").click()
        expect(other.locator("#start")).to_be_visible()
        expect(first.locator("#notice")).to_contain_text(
            "instance ended", timeout=25000
        )
        expect(first.locator("#fields")).to_be_empty()
        expect(first.locator("#start")).to_be_enabled()
        print("Ended session cleared on both tabs")
    finally:
        context.close()


with sync_playwright() as driver:
    browser = driver.chromium.launch()
    try:
        for width, height in [(1280, 720), (375, 812)]:
            exercise(browser, sys.argv[1], width, height)
        exercise_reconnect(browser, sys.argv[1])
        exercise_ended(browser, sys.argv[1])
        if len(sys.argv) > 2:
            from expiry import exercise_expiry

            exercise_expiry(browser, sys.argv[2])
    finally:
        browser.close()
