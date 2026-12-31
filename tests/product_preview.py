"""Render the real dashboard from synthetic local sessions, without starting the tracker."""
import argparse
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

from playwright.sync_api import sync_playwright

from wellbeing import config
from wellbeing.classify import TabReports
from wellbeing.server import make_server
from wellbeing.storage import Store, calendar_totals, summary
from wellbeing.tracker import Tracker


def seed(store, now):
    # Rich synthetic history across 180 days: varied intensity bands, gaps, and one 9h+ outlier.
    sessions = [
        (8, "Notion", 18), (9, "VS Code", 42), (10, "Brave", 32),
        (11, "Figma", 47), (12, "Spotify", 21), (13, "VS Code", 36),
        (14, "Figma", 24), (15, "Brave", 15), (16, "Discord", 23),
        (17, "VS Code", 22), (18, "Spotify", 16), (19, "Slack", 14),
    ]
    for i in range(180):
        # Leave periodic unobserved gaps so hollow "no recorded activity" cells appear cleanly.
        if i in (4, 11, 22, 23, 39, 61, 62, 63, 95, 130, 131):
            continue
        day = now - timedelta(days=i)
        if i == 14:
            # Outlier day >= 8h (Band 5)
            start = day.replace(hour=9, minute=0).timestamp()
            store.add(start, start + 9 * 3600 + 1800, "VS Code", "", "", False)
            continue
        if i in (2, 8, 19, 27):
            # Quiet <1h day (Band 1)
            start = day.replace(hour=18, minute=0).timestamp()
            store.add(start, start + 2400, "Spotify", "", "", False)
            continue
        for hour, app, minutes in sessions:
            start = day.replace(hour=hour, minute=0).timestamp()
            mult = 60 if not i else (18 + (i * 17 + hour * 7) % 58)
            duration = minutes * mult
            site = ("github.com" if hour == 10 else "youtube.com") if app == "Brave" else ""
            store.add(start, start + duration, app, "", site, False)


def preview(url, interactive):
    target = Path("build/preview")
    target.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=not interactive)
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        page.set_default_timeout(7000)
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.goto(url)
        page.wait_for_selector("#wheel-icons img")
        if interactive:
            page.wait_for_event("close", timeout=0)
            return

        # 1. All 8 themes at 1280x800 (zero vertical scroll)
        for theme in ("light", "dark", "blossom", "lagoon", "studio", "midnight", "eclipse", "ember"):
            page.click("#palette-btn")
            page.click(f'[data-palette="{theme}"]')
            if theme == "dark":
                page.locator("#dashboard-themes").screenshot(path=target / "themes.png")
            page.click("#dashboard-themes .theme-done")
            assert page.evaluate("document.documentElement.scrollHeight <= innerHeight"), theme
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), theme
            page.screenshot(path=target / f"dashboard-{theme}.png")

        # 2. Desktop resolution matrix including laptop viewport with chrome/taskbar height
        page.click("#palette-btn")
        page.click('[data-palette="light"]')
        page.click("#dashboard-themes .theme-done")
        for w, h in [(1366, 768), (1536, 864), (1920, 1080), (1920, 1200), (2560, 1440), (1366, 648)]:
            page.set_viewport_size({"width": w, "height": h})
            assert page.evaluate("document.documentElement.scrollHeight <= innerHeight"), (w, h)
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (w, h)
            if (w, h) == (1366, 648):
                page.screenshot(path=target / "dashboard-1366x648.png")

        page.set_viewport_size({"width": 1366, "height": 768})
        page.set_default_timeout(5000)

        # 3. Insights Layer 1 + Layer 2 + Calendar Month & Year in Mint and Eclipse
        for theme in ("light", "eclipse"):
            page.click("#palette-btn")
            page.click(f'[data-palette="{theme}"]')
            page.click("#dashboard-themes .theme-done")
            page.click("#insights-btn")
            page.wait_for_selector("#heatmap-preview button")
            assert page.locator("#heatmap-preview button").count() == 30
            assert page.locator("#preview-heat-scale i[data-level]").count() == 5
            assert page.locator("#insight-list li").count() <= 2
            assert page.inner_text("#insights-headline").strip() != ""
            assert page.evaluate("document.getElementById('insights').scrollHeight <= document.getElementById('insights').clientHeight + 2"), theme
            page.locator("#insights").screenshot(path=target / f"insights-overview-{theme}.png")

            # Preview hover & keyboard jump into Month calendar
            first_prev = page.locator("#heatmap-preview button").first
            first_prev.hover()
            assert page.inner_text("#preview-readout") == first_prev.get_attribute("aria-label")
            page.locator("#open-calendar").click()
            page.wait_for_selector("#heatmap button")
            assert page.locator("#heat-scale i[data-level]").count() == 5
            page.locator("#insights").screenshot(path=target / f"calendar-month-{theme}.png")

            if theme == "light":
                # Verify keyboard navigation in Month view + Enter -> Timeline + Escape layering
                dates = page.locator("#heatmap button:not(:disabled)")
                assert page.locator('#heatmap button[tabindex="0"]').count() == 1
                dates.first.focus()
                for key, index in [("Home", 0), ("ArrowRight", 1), ("ArrowDown", 8), ("ArrowLeft", 7), ("End", dates.count() - 1)]:
                    page.keyboard.press(key)
                    assert dates.nth(index).evaluate("el => el === document.activeElement")
                    assert page.inner_text("#day-preview") == dates.nth(index).get_attribute("aria-label")
                page.keyboard.press("Enter")
                page.wait_for_selector("#timeline[open]")
                page.keyboard.press("Escape")
                page.wait_for_selector("#timeline", state="hidden")
                assert page.locator("#insights").evaluate("el => el.open")

                # Check Trends, Activity, Breakdown Layer 2 views
                page.click("#insights-back")
                page.click('#insights-nav [data-view="trends"]')
                page.wait_for_selector("#trends-bars .col")
                page.locator("#insights").screenshot(path=target / "insights-trends.png")
                page.click("#insights-back")
                page.click('#insights-nav [data-view="activity"]')
                page.wait_for_selector("#activity-bars .col")
                page.locator("#insights").screenshot(path=target / "insights-activity.png")
                page.click("#insights-back")
                page.click('#insights-nav [data-view="breakdown"]')
                page.wait_for_selector("#breakdown-list .row")
                page.locator("#insights").screenshot(path=target / "insights-breakdown.png")
                page.click("#insights-back")
                page.click("#open-calendar")
                page.wait_for_selector("#heatmap button")

            # Switch to Year heatmap
            page.click('[data-cal-mode="year"]')
            page.wait_for_selector(".year-grid button.year-cell")
            page.locator("#insights").screenshot(path=target / f"calendar-year-{theme}.png")
            if theme == "light":
                page.click("#year-list-toggle")
                page.wait_for_selector("#year-list li button")
                page.click("#year-list-toggle")
                page.wait_for_selector(".year-grid button.year-cell")
                # Escape from Layer 2 pops back to Layer 1 instead of closing Insights
                page.keyboard.press("Escape")
                assert page.locator("#insights-overview").is_visible()
                assert page.locator("#insights").evaluate("el => el.open")
                # Second Escape closes Insights
                page.keyboard.press("Escape")
                assert not page.locator("#insights").evaluate("el => el.open")
            else:
                page.click("#insights [data-close]")

        assert not errors, errors
        browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--interactive", action="store_true", help="Explore sample data until the window closes")
    args = parser.parse_args()
    now = datetime(2026, 5, 21, 20)
    with TemporaryDirectory() as temp, patch.multiple(
        config, DATA_DIR=Path(temp), CONFIG_PATH=Path(temp) / "config.json"
    ), patch("wellbeing.server.summary", side_effect=lambda db, name: summary(db, name, now)), patch(
        "wellbeing.server.calendar_totals", side_effect=lambda db, a, b: calendar_totals(db, a, b, now)
    ):
        store = Store(Path(temp) / "sample.db")
        seed(store, now)
        reports = TabReports()
        reports.put("Sample", "github.com", False, False, browser="brave.exe")
        tracker = Tracker(store, None, reports, config.load())
        tracker.status = "Sample data"
        server = make_server(0, store, tracker, reports)
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            preview(f"http://127.0.0.1:{server.server_port}/", args.interactive)
        finally:
            server.shutdown()
            thread.join()
            server.server_close()
            store.db.close()


if __name__ == "__main__":
    main()
