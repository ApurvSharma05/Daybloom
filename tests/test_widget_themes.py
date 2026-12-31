import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from wellbeing import config, widget_themes
from wellbeing.widget import _resolve_palette


class ThemePackTests(unittest.TestCase):
    def test_starter_packs_install_separately(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(config, "DATA_DIR", Path(temp)):
            catalog = widget_themes.gallery(config.DATA_DIR)
            self.assertEqual({pack["id"] for pack in catalog}, {"glass", "studio", "midnight", "lagoon", "blossom", "ember", "eclipse"})
            self.assertFalse(any(pack["installed"] for pack in catalog))
            original = _resolve_palette("glass")
            glass = widget_themes.read(widget_themes.CATALOG, "glass")
            widget_themes.install(config.DATA_DIR, glass)
            installed = _resolve_palette("glass")
            self.assertNotEqual(original, installed)
            self.assertEqual((installed["name"], installed["bg"], installed["glass"]), ("glass", glass["surface"], True))
            self.assertEqual([pack["id"] for pack in widget_themes.gallery(config.DATA_DIR) if pack["installed"]], ["glass"])

    def test_invalid_themes_cannot_replace_an_installed_pack(self):
        glass = widget_themes.read(widget_themes.CATALOG, "glass")
        with tempfile.TemporaryDirectory() as temp:
            data = Path(temp)
            widget_themes.install(data, glass)
            for invalid in ({"id": "../glass"}, {"id": "con"}, {"hero": ["#ffffff"]}, {"ink": glass["surface"]}):
                with self.assertRaises(ValueError):
                    widget_themes.install(data, {**glass, **invalid})
            self.assertEqual(widget_themes.installed(data, "glass"), glass)
