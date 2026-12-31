import json
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from .test_app import Base, T0
from wellbeing import config
from wellbeing.__main__ import register_startup, autostart_command
from wellbeing.classify import TabReports
from wellbeing.widget import DesktopWidget


class PrivacyTests(Base):
    def setUp(self):
        super().setUp()
        self.tracker.cfg = dict(config.DEFAULTS)
        self.sys.window = ("chrome.exe", "Secret - Google Chrome", "")

    def test_no_estimated_title(self):
        self.tracker.cfg["estimate_sites"] = True
        self.run_for(2)
        self.assertNotIn("Secret", self.store.export("json").decode())

    def test_no_domain_storage(self):
        self.reports.put("Secret", "example.org", False, False)
        self.tracker.cfg.update(store_domains=False, store_titles=True)
        self.run_for(2)
        self.assertEqual(self.store.between(0, 1e12)[0][3:5], ("", ""))

    def test_excluded_app(self):
        self.tracker.cfg["ignored_apps"] = ["chrome.exe"]
        self.run_for(4)
        self.assertFalse(self.store.between(0, 1e12))

    def test_excluded_subdomain(self):
        self.tracker.cfg["ignored_domains"] = ["example.org"]
        self.reports.put("Secret", "a.example.org", False, False)
        self.run_for(2)
        self.assertFalse(self.store.between(0, 1e12))
        self.assertFalse(config.excluded("notexample.org", self.tracker.cfg))

    def test_pause_clears_metadata(self):
        self.reports.put("Secret", "example.org", False, False)
        self.tracker.set_paused(True)
        self.assertIsNone(self.reports.recent())

    def test_csv_formula(self):
        self.store.add(1, 2, "Word", "=1+1", "", False)
        self.assertIn(b"'=1+1", self.store.export("csv"))
        self.assertEqual(json.loads(self.store.export("json"))[0]["title"], "=1+1")

    def test_partial_prune(self):
        self.store.add(10, 15, "Word", "", "", False)
        self.store.add(15, 30, "Word", "", "", False)
        self.store.prune(20)
        self.assertEqual(self.store.between(0, 100), [(20, 30, "Word", "", "", 0)])

    def test_retention(self):
        self.store.add(T0-90000, T0-89900, "Old", "", "", False)
        self.tracker.cfg["retention_days"] = 1
        self.run_for(2)
        self.assertNotIn(b"Old", self.store.export("json"))

    def test_config_update_failed(self):
        root = Path(self.dir.name)
        with patch.multiple(config, DATA_DIR=root, CONFIG_PATH=root/"config.json"):
            cfg = config.load()
            with patch.object(config.os, "replace", side_effect=PermissionError):
                with self.assertRaises(PermissionError):
                    config.update(cfg, store_titles=True)
            self.assertFalse(cfg["store_titles"])
            self.assertFalse(config.load()["store_titles"])

    def test_bad_config_not_overwritten(self):
        root = Path(self.dir.name)
        with patch.multiple(config, DATA_DIR=root, CONFIG_PATH=root/"config.json"):
            config.CONFIG_PATH.write_text("{")
            with self.assertRaises(ValueError):
                config.load()
            self.assertEqual(config.CONFIG_PATH.read_text(), "{")


class StateTests(unittest.TestCase):
    def test_no_prefix(self):
        reports = TabReports()
        reports.put("Home", "example.org", True, False)
        self.assertIsNone(reports.match("Homework"))
        self.assertEqual(reports.match("Home"), ("example.org", True, False))

    def test_expiry(self):
        reports = TabReports()
        with patch("wellbeing.classify.time.monotonic", side_effect=[0, 75]):
            reports.put("Home", "example.org", True, False)
            self.assertIsNone(reports.match("Home"))

    def test_no_private_data(self):
        reports = TabReports()
        reports.put("Secret", "secret.example", True, True)
        self.assertEqual(reports.recent()[1:4], ("", "", False))

    def test_config_validation(self):
        for bad in [{"store_titles": "false"}, {"idle_minutes": False},
                    {"ignored_domains": ["https://x.org"]}, {"port": 1234},
                    {"retention_days": -1}, {"ignored_apps": ["*"]}]:
            with self.assertRaises(ValueError):
                config.validate(bad)

    def test_startup(self):
        api = Mock()
        api.autostart_command_value.return_value = autostart_command()
        register_startup(api)
        api.set_autostart.assert_called_once_with(autostart_command())
        self.assertTrue(autostart_command().endswith('run.pyw" --silent'))
        api.autostart_command_value.return_value = None
        register_startup(api, False)
        api.set_autostart.assert_called_with(None)
        with self.assertRaises(OSError):
            register_startup(api)

    def test_quit(self):
        widget = DesktopWidget({}, Mock(), Mock(), "")
        widget._root = Mock()
        widget.stop()
        widget._poll_commands()
        widget._root.quit.assert_called_once()
        widget._root.destroy.assert_called_once()
        self.assertTrue(widget._cmds.empty())

    def test_pause_no_extra_timers(self):
        widget = DesktopWidget({}, Mock(), Mock(), "")
        widget._root = Mock()
        for _ in range(4):
            widget._toggle_pause()
        widget._root.after.assert_not_called()
