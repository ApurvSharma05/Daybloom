"""The icon store is disposable, tied to tracked history, and never exported."""
import base64
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from wellbeing import logos
from wellbeing.storage import Store


class LogoTests(unittest.TestCase):
    def test_every_bundled_logo_decodes(self):
        for table, kind in ((logos.APP, "app"), (logos.SITE, "site")):
            for name in table:
                icon = logos.fallback(kind, name)
                self.assertTrue(icon, name)
                self.assertTrue(logos.decode_favicon(icon.split(",")[1]))
        for host in ("youtube.com.example", "../youtube", "Private browsing"):
            self.assertIsNone(logos.fallback("site", host))

    def test_no_urls_or_oversized_uploads(self):
        for payload in ("https://example.org", "AAAA", "<svg>", "A"*24000, None,
                        base64.b64encode(b"\x89PNG\r\n\x1a\nbad").decode()):
            with self.assertRaises(ValueError):
                logos.decode_favicon(payload)

    def test_persistence_eviction_and_orphan_cleanup(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "activity.db"
            db = Store(path)
            blob = logos.decode_favicon(logos.fallback("site","youtube.com").split(",")[1])
            db.add(1, 20, "Studio", "", "video.example", False)
            db.add(30, 40, "Studio", "", "other.example", False)
            db.save_icon("app", "Studio", blob)
            db.save_icon("site", "video.example", blob)
            db.db.close()
            db = Store(path)
            try:
                result = {"apps":[{"name":"Studio"}], "sites":[{"name":"video.example"}]}
                db.add_logos(result, {})
                self.assertTrue(all(group[0].get("icon") for group in result.values()))
                self.assertNotIn(b"image/png", db.export("json"))
                for cfg in ({"ignored_domains":["example"]}, {"store_domains": False}):
                    hidden = {"sites":[{"name":"video.example"}]}
                    db.add_logos(hidden, cfg)
                    self.assertNotIn("icon", hidden["sites"][0])
                db.prune(25)
                self.assertFalse(db.has_favicon("video.example"))
                self.assertEqual(db.db.execute("select count(*) from icons").fetchone()[0], 1)
                with patch("wellbeing.storage.ICON_BUDGET", len(blob)):
                    db.save_icon("site", "other.example", blob)
                    self.assertEqual(db.db.execute("select name from icons").fetchall(), [("other.example",)])
                db.trim_after(29, 1)
                self.assertFalse(db.has_favicon("other.example"))
                db.add(50, 80, "Editor", "", "", False)
                db.save_icon("app", "Editor", blob)
                db.prune(float("inf"))
                self.assertEqual(db.db.execute("select count(*) from icons").fetchone()[0], 0)
            finally:
                db.db.close()
