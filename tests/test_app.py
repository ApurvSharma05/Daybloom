import json
import tempfile
import threading
import unittest
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

from daybloom.classify import TabReports, classify
from daybloom.server import make_server
from daybloom.storage import Store, summary
from daybloom.tracker import Tracker
from daybloom.widget import DARK, LIGHT, fmt_duration, render_donut, truncate

CFG = {"idle_minutes": 3, "passive_cap_minutes": 120, "poll_seconds": 1, "store_titles": True}
T0 = datetime(2026, 12, 30, 10, 0).timestamp()


class FakeSystem:
    window = ("EXCEL.EXE", "Model.xlsx - Excel", "")
    idle = 0.0
    passive = False

    def foreground(self):
        return self.window

    def idle_seconds(self):
        return self.idle

    def passive_activity(self):
        return self.passive


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.dir.name) / "t.db")
        self.sys, self.reports, self.now = FakeSystem(), TabReports(), T0
        self.tracker = Tracker(self.store, self.sys, self.reports, CFG, clock=lambda: self.now)

    def tearDown(self):
        self.store.db.close()
        self.dir.cleanup()

    def run_for(self, seconds, idle_grows=False):
        for _ in range(seconds):
            self.now += 1
            if idle_grows:
                self.sys.idle += 1
            self.tracker.tick()

    def total(self):
        return summary(self.store, "today", datetime.fromtimestamp(T0))["total"]


class TrackerTests(Base):
    def test_counts_active_time(self):
        self.tracker.tick()
        self.run_for(600)
        self.assertEqual(self.total(), 600)

    def test_idle_time_is_removed(self):
        self.tracker.tick()
        self.run_for(300)
        self.run_for(900, idle_grows=True)
        self.assertEqual(self.total(), 300)
        self.assertEqual(self.tracker.status, "idle")

    def test_call_keeps_counting(self):
        self.sys.passive = True
        self.tracker.tick()
        self.run_for(100)
        self.run_for(900, idle_grows=True)
        self.assertEqual(self.total(), 1000)

    def test_sleep_gap_lock_and_pause_not_counted(self):
        self.tracker.tick()
        self.run_for(60)
        self.now += 8 * 3600
        self.tracker.tick()
        self.run_for(60)
        self.sys.window = None
        self.run_for(60)
        self.sys.window = FakeSystem.window
        self.tracker.paused = True
        self.run_for(60)
        self.assertEqual(sum(r[1] - r[0] for r in self.store.between(0, 1e12)), 120)


class AggregationTests(Base):
    def test_midnight_hour_split_and_ranges(self):
        midnight = datetime(2026, 12, 30).timestamp()
        self.store.add(midnight - 1800, midnight + 5400, "Word", "a", "", 0)
        now = datetime(2026, 12, 30, 12)
        today, yesterday, week = (summary(self.store, r, now) for r in ("today", "yesterday", "week"))
        self.assertEqual((today["total"], yesterday["total"], week["total"]), (5400, 1800, 7200))
        self.assertEqual((today["hours"][0]["Word"], today["hours"][1]["Word"]), (3600, 1800))
        self.assertEqual(len(week["days"]), 7)
        self.assertEqual(week["days"][-1]["apps"], [("Word", 5400.0)])
        self.assertEqual(week["days"][-2]["apps"], [("Word", 1800.0)])

    def test_month_compares_through_same_local_time_across_new_year(self):
        now = datetime(2027, 1, 2, 12)
        for when, duration in ((datetime(2026, 12, 2, 11), 7200),
                               (datetime(2026, 12, 3, 8), 1800),
                               (datetime(2027, 1, 2, 11), 5400)):
            self.store.add(when.timestamp(), when.timestamp() + duration, "Browser", "", "example.org", False)

        month = summary(self.store, "month", now)
        comparison = month["comparison"]
        self.assertEqual((month["from"], month["to"], month["total"]), ("2027-01-01", "2027-01-02", 3600))
        self.assertEqual((comparison["from"], comparison["to"], comparison["total"]),
                         ("2026-12-01", "2026-12-02", 3600))
        self.assertEqual(comparison["days"], [{"date": "2026-12-01", "seconds": 0},
                                              {"date": "2026-12-02", "seconds": 3600}])
        self.assertEqual(month["apps"][0]["change_seconds"], 0)
        self.assertEqual(month["sites"][0]["change_seconds"], 0)

    def test_month_totals_keep_days_without_a_match_in_leap_february(self):
        for when, duration in ((datetime(2028, 2, 29, 10), 2400),
                               (datetime(2028, 3, 29, 10), 1200),
                               (datetime(2028, 3, 30, 10), 3600)):
            self.store.add(when.timestamp(), when.timestamp() + duration, "Word", "", "", False)

        month = summary(self.store, "month", datetime(2028, 3, 31, 9))
        comparison = month["comparison"]
        self.assertEqual((len(month["days"]), month["total"]), (31, 4800))
        self.assertEqual((comparison["to"], comparison["current_to"]), ("2028-02-29", "2028-03-29"))
        self.assertEqual((comparison["total"], comparison["current_total"]), (2400, 1200))
        self.assertEqual(month["apps"][0]["change_seconds"], -1200)

    def test_month_without_previous_history_omits_changes(self):
        self.store.add(T0, T0 + 600, "Word", "", "", False)
        month = summary(self.store, "month", datetime.fromtimestamp(T0 + 600))
        self.assertEqual(month["total"], 600)
        self.assertEqual(month["comparison"]["total"], 0)
        self.assertNotIn("change_seconds", month["apps"][0])


class WidgetTests(unittest.TestCase):
    def test_formatting_and_donut_render(self):
        self.assertEqual(fmt_duration(0), "0m")
        self.assertEqual(fmt_duration(45), "45s")
        self.assertEqual(fmt_duration(125), "2m")
        self.assertEqual(fmt_duration(3720), "1h 2m")
        self.assertEqual(truncate("Visual Studio Code", 12), "Visual Stud…")
        apps = [{"name": "VS Code", "seconds": 1200}, {"name": "Chrome", "seconds": 600}]
        for palette in (LIGHT, DARK):
            img = render_donut(120, 14, 1800, apps, palette, paused=False)
            self.assertEqual(img.size, (120, 120))
            self.assertEqual(img.mode, "RGBA")
        empty = render_donut(52, 7, 0, [], DARK, paused=True)
        self.assertEqual(empty.size, (52, 52))


class ClassifyTests(unittest.TestCase):
    def test_browser_titles(self):
        r = TabReports()
        edge = classify("msedge.exe", "Inbox - Gmail and 3 more pages - Work - Microsoft\u200b Edge", "", r)
        self.assertEqual(edge[:4], ("Microsoft Edge", "Inbox - Gmail", "Gmail", True))
        r.put("Inbox - Gmail", "mail.google.com", True, False)
        self.assertEqual(classify("chrome.exe", "Inbox - Gmail - Google Chrome", "", r),
                         ("Google Chrome", "Inbox - Gmail", "mail.google.com", False, True))

    def test_private_windows_store_no_title(self):
        r = TabReports()
        got = classify("firefox.exe", "Secret — Mozilla Firefox Private Browsing", "", r)
        self.assertEqual(got[1:3], ("", "Private browsing"))
        r.put("Secret", "", False, True)
        got = classify("chrome.exe", "Secret - Google Chrome", "", r)
        self.assertEqual(got[1:3], ("", "Private browsing"))


class FakeWidget:
    def __init__(self):
        self.visible = True

    def set_visible(self, val):
        self.visible = bool(val)


class ServerTests(Base):
    def setUp(self):
        super().setUp()
        self.widget = FakeWidget()
        self.server = make_server(0, self.store, self.tracker, self.reports, widget=self.widget)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        super().tearDown()

    def code(self, path, body=None, headers={}):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", headers=headers,
                                     data=None if body is None else json.dumps(body).encode())
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(req) as res:
                return res.status
        except urllib.error.HTTPError as e:
            with e:
                return e.code

    def test_health_recognizes_both_extension_generations(self):
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        origin = {"Origin": "chrome-extension://" + "a"*32}
        for headers, expected in [({}, "daybloom"), (origin, "wellbeing"),
                                  ({**origin, "X-Daybloom": "1"}, "daybloom")]:
            req = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/health", headers=headers)
            with opener.open(req) as response:
                self.assertEqual(json.load(response)["app"], expected)

    def test_upgrade_headers_are_mutually_exclusive(self):
        origin = {"Origin": f"http://127.0.0.1:{self.port}"}
        old = {**origin, "X-Wellbeing": "1"}
        self.assertEqual(self.code("/api/pause", {"paused": True}, old), 200)
        self.assertEqual(self.code("/api/pause", {"paused": False}, {**old, "X-Daybloom": "1"}), 403)

    def test_extension_icon_requires_a_matched_saved_tab(self):
        from daybloom.logos import fallback
        ext = {"Origin": "chrome-extension://" + "a"*32, "X-Daybloom": "1"}
        own = {"Origin": f"http://127.0.0.1:{self.port}", "X-Daybloom": "1"}
        tab = dict(browser="chrome.exe", domain="music.example", title="Song")
        body = dict(browser=tab["browser"], domain=tab["domain"],
                    png=fallback("site","youtube.com").split(",")[1])
        self.assertEqual(self.code("/api/favicon", body, ext), 403)
        for patch in (dict(ignored_domains=["music.example"]), dict(store_domains=False),
                      dict(ignored_apps=["chrome.exe"])):
            self.tracker.cfg = dict(CFG, **patch)
            self.assertEqual(self.code("/api/tab", tab, ext), 204)
            self.assertEqual(self.code("/api/favicon", body, ext), 403)
        self.tracker.cfg = dict(CFG)
        self.assertEqual(self.code("/api/tab", dict(tab, incognito=True), ext), 204)
        self.assertEqual(self.code("/api/favicon", body, ext), 403)
        self.assertEqual(self.code("/api/tab", tab, ext), 204)
        self.assertEqual(self.code("/api/favicon", body, own), 403)
        self.assertEqual(self.code("/api/favicon", dict(body,png="not a png"), ext), 400)
        self.assertEqual(self.code("/api/favicon", body, ext), 204)
        self.run_for(2)
        self.assertFalse(self.store.has_favicon(tab["domain"]))
        self.sys.window = ("chrome.exe", "Song - Google Chrome", "")
        self.run_for(2)
        self.assertTrue(self.store.has_favicon(tab["domain"]))
        self.tracker.set_paused(True)
        self.assertEqual(self.code("/api/favicon", body, ext), 403)
        self.assertEqual(self.code("/api/delete", dict(confirm="DELETE",before="all"), own), 200)
        self.assertFalse(self.store.has_favicon(tab["domain"]))

    def test_access_rules(self):
        own = f"http://127.0.0.1:{self.port}"
        tab = {"title": "x", "domain": "x.com"}
        self.assertEqual(self.code("/api/health"), 200)
        self.assertEqual(self.code("/api/tab", tab, {"Origin": "chrome-extension://abc", "X-Daybloom": "1"}), 403)
        self.assertEqual(self.code("/"), 200)
        self.assertEqual(self.code("/favicon.svg"), 200)
        self.assertEqual(self.code("/api/summary?range=week"), 200)
        self.assertEqual(self.code("/api/extension/summary?browser=brave.exe"), 200)
        self.assertEqual(self.code("/api/extension/summary", headers={"Host": "evil.example"}), 403)
        self.assertEqual(self.code("/api/summary", headers={"Host": "evil.example"}), 403)
        self.assertEqual(self.code("/api/tab", tab, {"Origin": "https://evil.example"}), 403)
        self.assertEqual(self.code("/api/tab", tab, {"Origin": "chrome-extension://aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}), 403)
        self.assertEqual(self.code("/api/tab", tab, {"Origin": "chrome-extension://aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "X-Daybloom": "1"}), 204)
        # Synthetic test report must validate headers and return 204 without overwriting latest report.
        before_latest = dict(self.reports.latest)
        self.assertEqual(self.code("/api/tab", {"title": "__daybloom_ping__", "domain": "test.invalid", "test": True},
                                   {"Origin": "chrome-extension://aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "X-Daybloom": "1"}), 204)
        self.assertEqual(self.reports.latest, before_latest)
        # Extension summary must never expose window titles and must honor privacy flags.
        self.store.add(T0, T0 + 180, "Brave", "SECRET_TITLE", "youtube.com", 0)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f"http://127.0.0.1:{self.port}/api/extension/summary?browser=brave.exe") as res:
            ext_sum = json.loads(res.read())
        self.assertNotIn("SECRET_TITLE", json.dumps(ext_sum))
        self.assertLessEqual(len(ext_sum["apps"]), 3)
        self.assertLessEqual(len(ext_sum["sites"]), 3)
        self.reports.put("Incog", "", False, True, browser="brave.exe")
        with opener.open(f"http://127.0.0.1:{self.port}/api/extension/summary?browser=brave.exe") as res:
            inc_sum = json.loads(res.read())
        self.assertTrue(inc_sum["current_private"])
        self.assertEqual(inc_sum["current_domain"], "")
        self.assertEqual(self.code("/api/pause", {"paused": True}, {"Origin": "https://evil.example"}), 403)
        self.assertEqual(self.code("/api/pause", {"paused": False}, {"Origin": "chrome-extension://aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}), 403)
        self.assertEqual(self.code("/api/pause", {"paused": True}, {"Origin": own, "X-Daybloom": "1"}), 200)
        self.assertTrue(self.tracker.paused)
        self.assertEqual(self.code("/api/pause", {"paused": False},
                                   {"Origin": "chrome-extension://aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "X-Daybloom": "1"}), 200)
        self.assertFalse(self.tracker.paused)
        self.assertEqual(self.code("/api/widget", {"visible": False}, {"Origin": "https://evil.example"}), 403)
        self.assertEqual(self.code("/api/widget", {"visible": False}, {"Origin": own, "X-Daybloom": "1"}), 200)
        self.assertFalse(self.widget.visible)
        headers = {"Origin": own, "X-Daybloom": "1"}
        self.assertEqual(self.code("/api/pause", {"paused": "false"}, headers), 400)
        self.assertEqual(self.code("/api/settings", {"port": 1234}, headers), 400)
        self.assertEqual(self.code("/api/delete", {"before": "all"}, headers), 400)
        changes = []
        self.server.set_startup = lambda enabled: changes.append(enabled)
        self.assertEqual(self.code("/api/startup", {"enabled": "false"}, headers), 400)
        self.assertEqual(self.code("/api/startup", {"enabled": False}, headers), 200)
        self.assertEqual(changes, [False])
        self.server.quit_app = lambda: changes.append("quit")
        self.assertEqual(self.code("/api/quit", {}, headers), 400)
        self.assertEqual(self.code("/api/quit", {"confirm": "QUIT"}, headers), 200)
        self.assertEqual(changes, [False, "quit"])
        for path in ("/api/quit", "/api/settings", "/api/delete", "/api/export", "/api/widget", "/api/startup"):
            self.assertEqual(self.code(path, {}, {"Origin": own}), 403)
            self.assertEqual(self.code(path, {}, {"Origin": "chrome-extension://aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "X-Daybloom": "1"}), 403)


if __name__ == "__main__":
    unittest.main()
