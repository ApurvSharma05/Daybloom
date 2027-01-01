"""Optional local dashboard smoke test. Requires Playwright and Chrome."""
import tempfile
import threading
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import sync_playwright
from daybloom import config
from daybloom.server import make_server
from daybloom.tracker import Tracker
from daybloom.storage import Store, calendar_totals, summary
from daybloom.classify import TabReports


def main():
    today = datetime(2026, 12, 20, 12)
    with tempfile.TemporaryDirectory() as tmp, patch.multiple(
            config, DATA_DIR=Path(tmp), CONFIG_PATH=Path(tmp)/"config.json"), patch(
            "daybloom.server.summary", side_effect=lambda db, name: summary(db, name, today)), patch(
            "daybloom.server.calendar_totals", side_effect=lambda db, a, b: calendar_totals(db, a, b, today)):
        db = Store(Path(tmp)/"test.db")
        now = today.timestamp()
        db.add(now-90, now, "Test", "Demo", "", False)
        for i in range(8):
            db.add(now-30, now, "Studio " + str(i), "", "site" + str(i) + ".example", False)
        db.add(now-50, now, "Spotify", "", "youtube.com", False)
        previous = datetime(2026, 11, 20, 11).timestamp()
        db.add(previous, previous+1800, "Spotify", "", "youtube.com", False)
        reports = TabReports()
        tracker = Tracker(db, None, reports, config.load())
        from daybloom.icons import app_icon
        import sys
        db.save_icon("app", "Test", app_icon(sys.executable))
        server = make_server(0, db, tracker, reports)
        startup = {"state": "registered"}
        server.startup_status = lambda: startup["state"]

        def change_startup(enabled):
            startup["state"] = "registered" if enabled else "off"
            return startup["state"]

        server.set_startup = change_startup
        stopped = threading.Event()
        server.quit_app = stopped.set
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(channel="chrome", headless=True)
                page = browser.new_page()
                page.set_default_timeout(4000)
                errors = []
                page.on("pageerror", lambda err: errors.append(str(err)))
                page.add_init_script("localStorage.setItem('wellbeing-theme', 'dark')")
                page.goto("http://127.0.0.1:%d" % server.server_port)
                page.wait_for_selector("#welcome[open]")
                assert page.evaluate("localStorage.getItem('daybloom-theme')") == "dark"
                assert "Registered" in page.inner_text("#welcome-start")
                page.click("#welcome-options")
                assert page.is_checked("#startup-toggle")
                page.click("#startup-toggle")
                page.locator("#startup-note").filter(has_text="No startup").wait_for()
                assert startup["state"] == "off"
                page.reload()
                page.wait_for_selector("#rank-rows button")
                assert page.title() == "Daybloom"
                page.click("#palette-btn")
                page.wait_for_selector("#dashboard-themes[open]")
                for mode in ("light", "dark"):
                    choices = page.locator(f"#{mode}-palettes button")
                    assert choices.count() == 4
                    for choice in choices.all():
                        choice.click()
                        assert choice.get_attribute("aria-pressed") == "true"
                        assert page.evaluate("getComputedStyle(document.documentElement).colorScheme") == mode
                page.click('[data-palette="ember"]')
                page.click("#match-widget-theme")
                page.locator("#palette-note").filter(has_text="Widget matched to Ember.").wait_for()
                assert tracker.cfg["widget_theme"] == "ember"
                page.reload()
                page.wait_for_selector('html[data-theme="dark"]')
                assert page.text_content("#appearance") == "Ember"
                page.click("#settings-btn")
                page.click("#appearance")
                page.click("#system-theme")
                page.click("#dashboard-themes .theme-done")
                page.click("#close-settings")
                assert page.get_attribute("html", "data-theme") == "system"
                page.wait_for_selector("#rank-rows button")
                page.wait_for_selector("#rank-rows .badge img")
                assert page.eval_on_selector("#rank-rows .badge img", "img => img.naturalWidth === 32")
                assert page.locator("#wheel-chart circle").count() == 7
                page.locator("#wheel-icons button").first.click()
                page.wait_for_selector("#inspect[open]")
                page.click("#clear")
                assert not page.is_visible("#welcome")
                page.click("#settings-btn")
                assert not page.is_checked("#startup-toggle")
                page.click("#startup-toggle")
                page.locator("#startup-note").filter(has_text="Registered").wait_for()
                page.click("#close-settings")
                page.click("#rank-sites")
                page.wait_for_selector("#rank-rows .badge img")
                page.click("#more-ranked")
                assert page.locator("#results .row").count() == 9
                page.fill("#filter","YOUTuBe")
                page.click("#results button")
                assert page.inner_text("#detail-caption") == "Time by hour"
                page.click("#back")
                assert page.input_value("#filter") == "YOUTuBe"
                page.keyboard.press("Escape")
                page.click('[data-range="month"]')
                page.wait_for_selector("#comparison-legend")
                assert page.locator("#days .col").count() == 20
                assert page.locator("#days .previous-bar:not(.zero)").count() == 1
                assert page.inner_text("#comparison-period") == "Dec 1 – Dec 20 vs Nov 1 – Nov 20"
                assert page.inner_text("#rank-secondary") == "Change"
                assert "−29m" in page.inner_text("#rank-rows")
                page.click("#compare")
                assert not page.is_visible("#comparison-legend")
                assert page.locator("#days .previous-bar").count() == 0
                assert page.inner_text("#rank-secondary") == "Share"
                page.click("#compare")
                page.locator("#days .col").last.click()
                assert page.inner_text("#detail-caption") == "Nov 20 · 30m"
                page.click("#clear")
                page.set_viewport_size({"width": 320, "height": 568})
                page.click("#activity-open")
                assert page.is_visible("#comparison-legend")
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                page.click("#activity-dialog [data-close]")
                page.set_viewport_size({"width": 1280, "height": 800})
                page.click('[data-range="today"]')
                page.wait_for_selector("#hours-card")
                page.click("#breakdown")
                page.click("#legend button")
                page.wait_for_selector("#inspect")
                page.click("#clear")
                page.click("#split [data-close]")
                page.click("#hours .col")
                page.wait_for_selector("#inspect")
                page.click("#clear")
                page.click("#pause")
                page.get_by_role("button", name="Resume", exact=True).wait_for()
                page.click("#pause")
                page.get_by_role("button", name="Pause", exact=True).wait_for()
                assert not tracker.paused
                page.click('[data-range="week"]')
                page.wait_for_selector("#days-card")
                page.click("#show-hours")
                assert page.is_visible("#hours-card") and not page.is_visible("#days-card")
                page.click("#show-days")
                for width,height in ((1366,648),(1280,720),(1024,600),(820,640),(740,640),(390,800),(320,568)):
                    page.set_viewport_size(dict(width=width,height=height))
                    assert page.evaluate("document.documentElement.scrollHeight <= innerHeight"), (width,height)
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                page.click("#activity-open")
                page.click("#days .col")
                page.click("#back")
                page.click("#activity-dialog [data-close]")
                page.set_viewport_size(dict(width=1280,height=800))
                page.click('[data-range="today"]')
                page.wait_for_selector("#days-card", state="hidden")
                for width in (1280, 960, 820, 700, 390, 320):
                    page.set_viewport_size({"width": width, "height": 800})
                    assert page.eval_on_selector("#kpi-total small", "e => getComputedStyle(e).display === 'inline'")
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                    assert page.evaluate("document.documentElement.scrollHeight <= innerHeight"), width
                    page.click("#settings-btn")
                    page.wait_for_selector("#preferences")
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                    assert page.eval_on_selector("#settings", "e => e.scrollWidth <= e.clientWidth")
                    page.click("#close-settings")
                page.click("#settings-btn")
                assert not page.locator("#advanced").is_visible()
                page.click("#developer")
                page.fill("[name=idle_minutes]", "8")
                page.fill("[name=ignored_domains]", "example.org")
                page.click("#save-settings")
                page.get_by_text("Settings saved on this PC.").wait_for()
                assert tracker.cfg["ignored_domains"] == ["example.org"]
                assert tracker.cfg["idle_minutes"] == 8
                page.click("#close-settings")
                page.reload()
                page.click("#settings-btn")
                page.wait_for_selector("#advanced")
                page.fill("[name=idle_minutes]", "42")
                page.click("#developer")
                assert not page.locator("#advanced").is_visible()
                page.click("#save-settings")
                page.get_by_text("Settings saved on this PC.").wait_for()
                assert tracker.cfg["idle_minutes"] == 8
                assert tracker.cfg["ignored_domains"] == ["example.org"]
                page.click("#manage summary")
                for fmt in ("csv", "json"):
                    with page.expect_download() as download:
                        page.click("#" + fmt)
                    assert b"Demo" in download.value.path().read_bytes()
                page.once("dialog", lambda dialog: dialog.dismiss())
                page.click("#erase")
                assert db.between(0, 1e12)
                page.once("dialog", lambda dialog: dialog.accept())
                page.click("#erase")
                page.get_by_text("History deleted.", exact=False).wait_for()
                assert not db.between(0, 1e12)
                page.once("dialog", lambda d: d.dismiss())
                page.click("#quit-app")
                assert not stopped.is_set()
                page.once("dialog", lambda d: d.accept())
                page.click("#quit-app")
                page.wait_for_selector("#stopped[open]")
                assert stopped.is_set()
                assert not errors, errors
                browser.close()
                print("Chrome dashboard smoke test passed")
        finally:
            server.shutdown()
            thread.join()
            server.server_close()
            db.db.close()


if __name__ == "__main__":
    main()
