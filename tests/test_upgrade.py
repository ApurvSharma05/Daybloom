import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tests.test_app import Base


class UpgradeTests(Base):
    def test_old_backup_round_trip(self):
        self.store.add(10, 20, "Editor", "", "", False)
        backup = self.store.backup()
        self.assertEqual(backup["type"], "daybloom-history-backup")
        self.store.restore_backup(json.loads(json.dumps(dict(backup, type="wellbeing-history-backup"))))
        self.assertEqual(self.store.backup(), backup)

    def test_old_theme_normalized(self):
        from daybloom import widget_themes as themes
        theme = themes.read(themes.CATALOG, "glass")
        old = dict(theme, type="wellbeing-widget-theme")
        self.assertEqual(themes.validate(old)["type"], "daybloom-widget-theme")
        self.assertEqual(old["type"], "wellbeing-widget-theme")

    def test_sign_in_upgrade(self):
        from daybloom import winapi
        values = {"Wellbeing": "previous"}

        def read(key, name):
            if name not in values:
                raise FileNotFoundError
            return values[name], 1

        with patch.object(winapi, "winreg") as registry:
            registry.QueryValueEx.side_effect = read
            registry.SetValueEx.side_effect = lambda key, name, _, kind, value: values.update({name: value})
            registry.DeleteValue.side_effect = lambda key, name: values.pop(name, None)
            self.assertEqual(winapi.autostart_command_value(), "previous")
            winapi.set_autostart("current")
            self.assertEqual(values, {"Daybloom": "current"})
            winapi.set_autostart(None)
            self.assertFalse(winapi.autostart_enabled())

    def test_data_location(self):
        from daybloom.config import data_directory
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            old = root / "Wellbeing"
            new = root / "Daybloom"
            self.assertEqual(data_directory({"LOCALAPPDATA": tmp}), new)
            old.mkdir()
            self.assertEqual(data_directory({"LOCALAPPDATA": tmp}), old)
            new.mkdir()
            self.assertEqual(data_directory({"LOCALAPPDATA": tmp}), new)
            self.assertEqual(data_directory({"WELLBEING_DATA": str(old)}), old)
            self.assertEqual(data_directory({"DAYBLOOM_DATA": tmp}), root)

    def test_widget_focus_never_waits_on_ui_thread(self):
        import os
        from daybloom import winapi
        with patch.object(winapi, "_pid", return_value=os.getpid()), patch.object(winapi, "user32") as api:
            api.GetForegroundWindow.return_value = 1
            api.GetWindowTextLengthW.side_effect = AssertionError("synchronous window message")
            api.GetWindowTextW.side_effect = AssertionError("synchronous window message")
            window = winapi.foreground()
            self.assertEqual(window[:3], ("Daybloom.exe", "", "Daybloom"))
