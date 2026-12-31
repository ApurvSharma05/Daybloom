import json
from datetime import datetime
from unittest.mock import patch

from tests.test_app import Base
from wellbeing.storage import summary


class HistoryTests(Base):
    def test_range_deletion_keeps_both_sides_of_an_overlapping_session(self):
        self.store.add(10, 60, "Word", "Document", "", False)
        self.store.add(25, 28, "Steam", "", "", False)
        self.store.delete_between(20, 50)
        self.assertCountEqual(self.store.between(0, 100), [(10, 20, "Word", "Document", "", 0),
                                                           (50, 60, "Word", "Document", "", 0)])

    def test_timeline_clips_records_and_rejects_a_stale_delete(self):
        row_id = self.store.add(10, 40, "Word", "Document", "", False)
        rows, more = self.store.timeline(20, 30, 0)
        self.assertEqual(rows, [(row_id, 10, 20, 30, "Word", "", 0)])
        self.assertFalse(more)
        self.assertFalse(self.store.delete_session(row_id, 20))
        self.assertTrue(self.store.delete_session(row_id, 10))
        self.assertEqual(self.store.between(0, 100), [])

    def test_invalid_backup_preserves_history_and_valid_backup_restores_categories(self):
        self.store.add(10, 20, "Word", "Document", "", False)
        self.store.set_category("app", "Word", "Education")
        backup = json.loads(json.dumps(self.store.backup()))
        self.store.add(20, 30, "Steam", "", "", False)
        with self.assertRaises(ValueError):
            self.store.restore_backup(dict(backup, sessions=[[20, 10, "Wrong", "", "", 0]]))
        self.assertEqual(len(self.store.between(0, 100)), 2)
        self.store.restore_backup(backup)
        self.assertEqual(self.store.between(0, 100), [(10, 20, "Word", "Document", "", 0)])
        self.assertEqual(self.store.category_overrides(), {("app", "Word"): "Education"})

    def test_categories_count_each_session_once_and_respect_user_choice(self):
        now = datetime(2026, 12, 20, 12)
        self.store.add(now.timestamp() - 120, now.timestamp() - 60, "Google Chrome", "", "youtube.com", False)
        self.store.add(now.timestamp() - 60, now.timestamp(), "Steam", "", "", False)
        data = summary(self.store, "today", now)
        self.assertCountEqual(data["categories"], [("Entertainment", 60), ("Gaming", 60)])
        self.store.set_category("site", "youtube.com", "Education")
        updated = summary(self.store, "today", now)
        self.assertCountEqual(updated["categories"], [("Education", 60), ("Gaming", 60)])
        self.assertTrue(updated["sites"][0]["category_overridden"])
        self.assertEqual(sum(value for _, value in updated["categories"]), updated["total"])

    def test_missing_app_icon_is_retried_after_five_minutes(self):
        self.sys.window = ("excel.exe", "Spreadsheet", "", r"C:\test\excel.exe")
        with patch("wellbeing.icons.app_icon", side_effect=[None, b"icon"]) as icon:
            self.tracker.tick()
            self.run_for(3)
            self.assertEqual(icon.call_count, 1)
            self.now += 300
            self.tracker.tick()
            self.assertEqual(icon.call_count, 2)
            self.tracker.tick()
            self.assertEqual(icon.call_count, 2)
