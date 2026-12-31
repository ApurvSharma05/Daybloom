"""Render real popup assets in Chrome across all UI states and capture screenshots."""
import os
from pathlib import Path
from wellbeing.logos import fallback
from playwright.sync_api import sync_playwright

OUT = Path(os.environ.get("WELLBEING_POPUP_SHOTS", "")) if os.environ.get("WELLBEING_POPUP_SHOTS") else None

SAMPLE_SUMMARY = {
    "version": "1.9.0",
    "total": 26340,
    "status": "active",
    "paused": False,
    "site_source": "extension",
    "current_app": "Brave",
    "current_domain": "youtube.com",
    "current_icon": fallback("site", "youtube.com"),
    "current_domain_seconds": 5040,
    "current_private": False,
    "current_excluded": False,
    "current_audible": True,
    "report_age_seconds": 3.2,
    "extension_connected": True,
    "store_domains": True,
    "apps_count": 5,
    "sites_count": 4,
    "apps": [
        {"name": "Visual Studio Code", "seconds": 7920, "icon": fallback("app", "VS Code")},
        {"name": "Spotify", "seconds": 6180},
        {"name": "Brave", "seconds": 5760},
    ],
    "sites": [
        {"name": "youtube.com", "seconds": 5040, "icon": fallback("site","youtube.com"), "estimated": False},
        {"name": "reddit.com", "seconds": 2580, "estimated": False},
        {"name": "github.com", "seconds": 1320, "estimated": False},
    ],
}


def run_case(browser, name, theme, tab, summary, offline=False, malformed=False, dev_mode=False, open_settings=False, shot=False):
    page = browser.new_page(viewport={"width": 360, "height": 540}, color_scheme=theme)
    page.set_default_timeout(4000)
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))

    import json
    tab_json = json.dumps(tab)
    sum_json = json.dumps(summary)
    theme_json = json.dumps(theme)
    dev_json = "true" if dev_mode else "false"
    off_json = "true" if offline else "false"
    mal_json = "true" if malformed else "false"

    page.add_init_script(f"""
        const active = {tab_json};
        let state = {sum_json};
        const offline = {off_json};
        const malformed = {mal_json};
        const storeData = {{ appearance: {theme_json}, developerMode: {dev_json} }};
        window.chrome = {{
          storage: {{
            local: {{
              get: async (d) => ({{ ...d, ...storeData }}),
              set: async (p) => Object.assign(storeData, p),
            }}
          }},
          tabs: {{
            query: async () => active ? [active] : [],
            create: () => {{}},
          }},
          runtime: {{
            getManifest: () => ({{ version: "1.9.0" }}),
            sendMessage: async (msg) => {{
              if (msg?.type === "diagnostics") {{
                return {{
                  connected: !offline,
                  paused: Boolean(state?.paused),
                  serviceVersion: offline ? "" : "1.9.0",
                  lastReportAt: Date.now() - 3000,
                  lastHeartbeatAt: Date.now() - 18000,
                  lastError: offline ? "Desktop tracker offline" : "",
                  lastMethod: active?.incognito ? "private" : (offline ? "offline" : "extension"),
                  browser: "brave.exe",
                }};
              }}
              if (msg?.type === "test_report") return {{ ok: !offline }};
              return {{ ok: !offline }};
            }},
          }},
        }};
        window.fetch = async (url, opts) => {{
          if (!url.startsWith("http://127.0.0.1:8765/api/")) throw Error(url);
          if (offline) throw Error("offline");
          if (malformed) return {{ ok: true, status: 200, json: async () => ({{ broken: true }}) }};
          if (opts?.method === "POST") {{
            if (opts.headers["X-Wellbeing"] !== "1") throw Error("Missing X-Wellbeing header");
            state = {{ ...state, paused: JSON.parse(opts.body).paused }};
            return {{ ok: true, status: 200, json: async () => ({{ paused: state.paused }}) }};
          }}
          return {{ ok: true, status: 200, json: async () => state }};
        }};
    """)
    page.goto(Path("extension/popup.html").resolve().as_uri())
    page.wait_for_timeout(120)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), f"Horizontal overflow in {name}"
    if open_settings:
        page.click("#settings-btn")
        page.wait_for_selector("#view-settings", state="visible")
        page.wait_for_timeout(80)
    if shot and OUT:
        OUT.mkdir(parents=True, exist_ok=True)
        # Fit viewport height cleanly for screenshot capture if settings/dev panel is taller.
        full_h = page.evaluate("document.documentElement.scrollHeight")
        page.set_viewport_size({"width": 360, "height": max(480, min(600, full_h))})
        page.screenshot(path=str(OUT / f"{name}.png"), full_page=True)
    assert not errors, f"Page errors in {name}: {errors}"
    return page


def main():
    if OUT:
        OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        active_tab = {"incognito": False, "audible": True, "url": "https://www.youtube.com/watch?v=1"}

        # 1. Light & Dark active website
        p = run_case(browser, "01_light_active", "light", active_tab, SAMPLE_SUMMARY, shot=True)
        assert p.locator("#active-initial").is_visible()
        p.wait_for_selector("#active-initial img")
        p.wait_for_selector("#rank-list img")
        assert not p.locator("#active-icon").is_visible()
        assert p.locator("#pill-text").inner_text() == "Tracking"
        assert p.locator("#usage-chart circle").count() == 4
        assert p.locator("#wheel-logo img").is_visible()
        assert p.evaluate("document.documentElement.scrollHeight <= 600")
        assert p.locator("#tab-domain").inner_text() == "youtube.com"
        assert p.locator("#active-seconds").inner_text() == "1h 24m"
        assert p.locator("#audio-chip").is_visible()
        # Verify Websites | Apps tab toggle
        p.click("#tab-apps")
        assert "Visual Studio Code" in p.locator("#rank-list").inner_text()
        p.wait_for_selector("#rank-list img")
        p.click("#tab-sites")
        assert "youtube.com" in p.locator("#rank-list").inner_text()
        # Verify Pause/Resume round-trip
        p.click("#pause-btn")
        p.get_by_text("Resume", exact=True).wait_for()
        p.click("#pause-btn")
        p.get_by_text("Pause", exact=True).wait_for()
        p.close()

        p = run_case(browser, "02_dark_active", "dark", active_tab, SAMPLE_SUMMARY, shot=True)
        assert p.locator("#total").get_attribute("aria-label") == "7h 19m"
        p.close()

        # 3. Paused state
        paused_sum = dict(SAMPLE_SUMMARY, paused=True, status="paused")
        p = run_case(browser, "03_dark_paused", "dark", active_tab, paused_sum, shot=True)
        assert p.locator("#pill-text").inner_text() == "Paused"
        assert p.locator("#pause-label").inner_text() == "Resume"
        p.close()

        # 4. Offline state
        p = run_case(browser, "04_dark_offline", "dark", active_tab, None, offline=True, shot=True)
        assert p.locator("#pill-text").inner_text() == "Offline"
        assert p.locator("#pause-btn").is_disabled()
        p.close()

        # 5. Private browsing (zero domain leak!)
        priv_tab = {"incognito": True, "audible": True, "url": "https://secret-private.example/page"}
        priv_sum = dict(SAMPLE_SUMMARY, current_private=True, current_domain="", current_domain_seconds=0)
        p = run_case(browser, "05_dark_private", "dark", priv_tab, priv_sum, shot=True)
        assert "Private browsing" in p.locator("#tab-domain").inner_text()
        assert "secret-private" not in p.locator("body").inner_text()
        p.close()

        # 6. Empty state
        empty_sum = dict(SAMPLE_SUMMARY, total=0, status="starting", apps=[], sites=[], apps_count=0, sites_count=0,
                         current_domain="", current_domain_seconds=0)
        p = run_case(browser, "06_light_empty", "light", {"incognito": False, "audible": False, "url": "chrome://newtab"}, empty_sum, shot=True)
        assert p.locator("#rank-empty").is_visible()
        assert p.locator("#tab-domain").inner_text() == "New tab"
        p.close()

        # 7. Long domain names & 23h 59m
        long_host = "a" * 44 + ".very-long-example.org"
        long_tab = {"incognito": False, "audible": False, "url": f"https://{long_host}/path"}
        long_sum = dict(SAMPLE_SUMMARY, total=86340, current_domain=long_host, current_domain_seconds=86340,
                        sites=[{"name": long_host, "seconds": 86340, "estimated": False}],
                        apps=[{"name": "W" * 80, "seconds": 86340}])
        p = run_case(browser, "07_dark_long", "dark", long_tab, long_sum, shot=True)
        assert p.locator("#total").get_attribute("aria-label") == "23h 59m"
        assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")
        p.close()

        # 8. Excluded domain
        ex_sum = dict(SAMPLE_SUMMARY, current_excluded=True, current_domain="", current_domain_seconds=0)
        p = run_case(browser, "08_dark_excluded", "dark", active_tab, ex_sum, shot=False)
        assert p.locator("#tab-domain").inner_text() == "Excluded website"
        p.close()

        # 9. Malformed API response falls back safely to offline
        p = run_case(browser, "09_malformed", "dark", active_tab, None, malformed=True, shot=False)
        assert p.locator("#pill-text").inner_text() == "Offline"
        p.close()

        # 10. Settings panel (normal mode)
        p = run_case(browser, "10_settings_normal", "dark", active_tab, SAMPLE_SUMMARY, dev_mode=False, open_settings=True, shot=True)
        assert not p.locator("#dev-panel").is_visible()
        p.close()

        # 11. Developer mode ON
        p = run_case(browser, "11_settings_devmode", "dark", active_tab, SAMPLE_SUMMARY, dev_mode=True, open_settings=True, shot=True)
        assert p.locator("#dev-panel").is_visible()
        assert p.evaluate("document.documentElement.scrollHeight <= 600"), "Dev mode exceeds Chromium 600px popup ceiling"
        p.click("#test-report-btn")
        p.get_by_text("Test report accepted", exact=False).wait_for()
        p.close()

        browser.close()
        print("Chrome popup fixtures passed (11 checks across dark/light/states/settings/dev mode)")


if __name__ == "__main__":
    main()
