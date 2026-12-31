"""The icon store is disposable, tied to tracked history, and never exported."""
import base64
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from wellbeing import logos
from wellbeing.storage import Store


class LogoTests(unittest.TestCase):
    def test_specific_brand_before_parent_and_aliases(self):
        from wellbeing import categories, classify
        self.assertEqual(logos.fallback("site", "m.youtube.com"), logos.fallback("site", "youtube.com"))
        self.assertNotEqual(logos.fallback("site", "music.youtube.com"), logos.fallback("site", "youtube.com"))
        self.assertIsNone(logos.fallback("site", "notyoutube.com"))
        self.assertEqual(logos.fallback("app", "WhatsApp.Root"), logos.fallback("app", "WhatsApp"))
        self.assertEqual(logos.fallback("app", "WhatsApp Desktop"), logos.fallback("app", "WhatsApp"))
        self.assertEqual(classify.app_name("WhatsApp.Root.exe", "WhatsApp.Root"), "WhatsApp")
        self.assertEqual(classify.app_name("AppHost.exe", "WhatsApp.Root"), "WhatsApp")
        self.assertEqual(categories.default_category("app", "WhatsApp.Root"), "Social")
        self.assertEqual(categories.default_category("site", "chess.com"), "Gaming")
        self.assertEqual(logos.fallback("site", "www.chess.com"), logos.fallback("site", "chess.com"))
        # Historical WhatsApp.Root rows keep the crisp bundled logo even if an old icon was cached.
        with tempfile.TemporaryDirectory() as d:
            db = Store(Path(d) / "t.db")
            try:
                stale = logos.decode_favicon(logos.fallback("site", "youtube.com").split(",")[1])
                db.add(1, 20, "WhatsApp.Root", "", "", False)
                db.save_icon("app", "WhatsApp.Root", stale)
                res = {"apps": [{"name": "WhatsApp.Root"}]}
                db.add_logos(res, {})
                self.assertEqual(res["apps"][0]["icon"], logos.fallback("app", "WhatsApp"))
            finally:
                db.db.close()

    @unittest.skipUnless(sys.platform == "win32", "Windows shortcuts")
    def test_historical_shortcut_icon_and_remote_rejection(self):
        from wellbeing import icons
        header = bytearray(76)
        header[:20] = bytes.fromhex("4c000000 01140200 0000 0000 c000 000000000046")
        struct.pack_into("<I", header, 20, 128 | 64 | 32)
        struct.pack_into("<i", header, 56, -2)
        def string(value):
            encoded = str(value).encode("utf-16le")
            return struct.pack("<H", len(encoded)//2) + encoded
        with tempfile.TemporaryDirectory() as temp, patch.object(icons, "app_icon", return_value=b"icon") as read:
            link = Path(temp) / "Game.lnk"
            icon = Path(temp) / "Game.ico"
            icon.touch()
            with patch.object(icons, "_shortcuts", return_value={"game": link}):
                link.write_bytes(header + string("--ignored") + string(icon))
                self.assertEqual(icons._installed("game", -1), b"icon")
                read.assert_called_once_with(str(icon), -2)
                for epoch, content in enumerate((b"broken", header + string("") + string(r"\\host\share\game.ico"))):
                    link.write_bytes(content)
                    self.assertIsNone(icons._installed("game", -2-epoch))
                self.assertEqual(read.call_count, 1)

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
