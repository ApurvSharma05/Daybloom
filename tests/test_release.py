from datetime import datetime
from unittest.mock import patch

from .test_app import Base, T0
from wellbeing import config
from wellbeing.storage import summary


class ContinuityTests(Base):
    def test_idle_after_clock_rollback_preserves_prior_sessions(self):
        self.tracker.tick()
        self.run_for(20)
        self.now -= 3600
        self.sys.idle = 900
        self.tracker.tick()
        self.assertEqual(self.total(), 20)

    def test_old_idle_on_start_cannot_trim_prior_history(self):
        self.store.add(self.now-80, self.now-10, "Previous", "", "", False)
        self.sys.idle = 179
        self.tracker.tick()
        self.run_for(1, idle_grows=True)
        self.assertEqual(self.total(), 70)

    def test_passive_credit_survives_audio_stopping(self):
        self.sys.window = ("chrome.exe", "Film - Google Chrome", "")
        self.reports.put("Film", "video.example", True, False)
        self.tracker.tick()
        self.run_for(100, idle_grows=True)
        self.reports.clear()
        self.run_for(90, idle_grows=True)
        self.assertEqual(self.total(), 100)

    def test_immediate_resume_status(self):
        self.tracker.set_paused(True)
        self.tracker.set_paused(False)
        self.assertNotEqual(self.tracker.status, "paused")

    def test_lightweight_totals_agree(self):
        day = datetime.fromtimestamp(T0).replace(hour=0).timestamp()
        for start, end in [(-10, 60), (50, 75), (86410, 86500)]:
            self.store.add(day+start, day+end, "Word", "secret", "", False)
        now = datetime.fromtimestamp(T0)
        full = summary(self.store, "today", now)
        card = self.store.widget_summary(now)
        self.assertEqual(card["total"], full["total"])
        self.assertEqual(card["apps"], [{"name": "Word", "seconds": 85}])
        self.assertNotIn("secret", str(card))

    def test_browser_isolation(self):
        self.reports.put("Home", "a.example", True, False, browser="chrome.exe")
        self.reports.put("Home", "b.example", False, False, browser="brave.exe")
        self.assertEqual(self.reports.match("Home", "chrome.exe"), ("a.example", True, False))
        self.assertIsNone(self.reports.match("Home", "msedge.exe"))
        self.reports.put("", "", False, True, browser="brave.exe")
        self.assertTrue(self.reports.match("Home", "brave.exe")[2])
        self.assertFalse(self.reports.match("Home", "chrome.exe")[2])

    def test_exclusion_is_browser_specific(self):
        self.reports.put("", "", False, False, excluded=True, browser="brave.exe")
        self.sys.window = ("msedge.exe", "Page", "")
        self.run_for(2)
        self.assertEqual(self.tracker.status, "active")
        self.sys.window = ("brave.exe", "Page", "")
        self.run_for(2)
        self.assertEqual(self.tracker.status, "excluded")

    def test_invalid_widget_fields(self):
        for changes in (dict(widget_opacity=1.2), dict(widget_theme="unknown"),
                        dict(widget_x=False), dict(show_widget=1)):
            with self.assertRaises(ValueError):
                config._check_local({**config.DEFAULTS, **changes})

    def test_stale_widget_preserves_new_privacy_options(self):
        from pathlib import Path
        root = Path(self.dir.name)
        with patch.multiple(config, DATA_DIR=root, CONFIG_PATH=root / "config.json"):
            tracker = config.load()
            widget = config.load()
            config.update(tracker, ignored_apps=["Bank.exe"])
            config.update(widget, widget_x=45)
            saved = config.load()
            self.assertEqual(saved["ignored_apps"], ["bank.exe"])
            self.assertEqual(saved["widget_x"], 45)

    def test_wrong_service_on_loopback(self):
        from wellbeing.__main__ import existing_tracker
        with patch("http.client.HTTPConnection") as connect:
            response = connect.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = b'{"app":"something else"}'
            self.assertFalse(existing_tracker(8765))
            response.read.return_value = b'{"app":"wellbeing"}'
            self.assertTrue(existing_tracker(8765))

    def test_export_snapshot_across_chunks(self):
        import json
        with self.store.db:
            self.store.db.executemany(
                "INSERT INTO sessions(start,end,app,title,site,estimated) VALUES(1,2,?,?,?,0)",
                (("Editor", "Unicode " + chr(233)*200, "") for _ in range(800)))
        chunks = self.store.export_chunks("json")
        first = next(chunks)
        self.store.add(3, 4, "Later", "", "", False)
        rows = json.loads(first + b"".join(chunks))
        self.assertEqual(len(rows), 800)
        self.assertEqual(rows[-1]["app"], "Editor")
        self.assertEqual(len(json.loads(self.store.export("json"))), 801)
