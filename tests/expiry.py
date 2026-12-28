"""Check the published web client against a single-slot, short-lived service."""

import os
import sys
import time

from playwright.sync_api import expect, sync_playwright


def sdk_expiry(base):
    """Use the same one-slot EVM service as the browser test."""
    from chainpit import Challenge

    with Challenge(base) as session:
        original = session.start().player.address
        with Challenge(base) as waiting:
            try:
                waiting.start()
            except RuntimeError as error:
                assert "409" in str(error)
            else:
                raise AssertionError("Expected one player slot")
        assert 0 < session.remaining <= 20
        time.sleep(session.remaining + 2)
        assert not session.status()["active"]
        assert session.start().player.address != original
    assert not session.status()["active"]
    print("SDK capacity, expiry, reconnect and cleanup passed")


def exercise_expiry(browser, base):
    """Use a disposable server with one slot and a short lifetime."""
    first = browser.new_page(viewport={"width": 375, "height": 812})
    waiting = browser.new_page()

    def launch(page):
        return page.get_by_role("button", name="Launch instance", exact=False)

    try:
        first.goto(base)
        waiting.goto(base)
        launch(first).click()
        expect(first.locator("#verify")).to_be_visible(timeout=310000)
        expect(first.locator("#remaining")).to_have_class("urgent")
        launch(waiting).click()
        expect(waiting.locator("#notice")).to_contain_text(
            "All instances are in use", timeout=30000
        )
        expect(launch(waiting)).to_be_enabled()
        expect(first.locator("#notice")).to_contain_text("expired", timeout=30000)
        expect(launch(first)).to_be_visible()
        expect(first.locator("#fields")).to_be_empty()
        with waiting.expect_response(base + "/api/start", timeout=310000) as retry:
            launch(waiting).click()
        assert retry.value.ok, f"Retry after expiry returned HTTP {retry.value.status}"
        expect(waiting.locator("#verify")).to_be_visible()
        expect(waiting.locator("#notice")).to_be_empty()
        expect(waiting.locator("#notice")).to_contain_text("expired", timeout=30000)
        expect(launch(waiting)).to_be_visible()
        expect(waiting.locator("#fields")).to_be_empty()
        print("Capacity, retry and expiry at both screen sizes passed")
    finally:
        first.close()
        waiting.close()


if __name__ == "__main__":
    if "--sdk" in sys.argv:
        sdk_expiry(sys.argv[1])
    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel=os.getenv("CHAINPIT_TEST_BROWSER"))
        try:
            exercise_expiry(browser, sys.argv[1])
        finally:
            browser.close()
