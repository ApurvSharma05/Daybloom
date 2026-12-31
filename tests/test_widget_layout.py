"""Exercise layout and visual invariants on real Tk windows across 100%-200% DPI scaling."""
import ctypes
from ctypes import wintypes
import tkinter as tk
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from wellbeing import config, logos, widget_themes
from wellbeing.widget import (
    DARK,
    LIGHT,
    DesktopWidget,
    _get_hwnd,
    _duration_parts,
    render_hero_card,
    render_pill_button,
    render_progress_bar,
    render_vector_icon,
)


class WidgetLayout(unittest.TestCase):
    def test_acrylic_uses_the_window_region(self):
        from wellbeing import winapi
        def check_policy(hwnd, pointer):
            data = pointer._obj
            self.assertEqual(data.attribute, 19)
            policy = ctypes.cast(data.policy, ctypes.POINTER(wintypes.DWORD))
            self.assertEqual(policy[0], 4)
            self.assertTrue(policy[1] & 0x10)
            return 1

        with patch.object(winapi.user32, "SetWindowCompositionAttribute", check_policy):
            self.assertTrue(winapi.set_widget_backdrop(1, .88))

    def test_glass_region_and_controls_after_expanding(self):
        from wellbeing import winapi
        with tempfile.TemporaryDirectory() as temp, patch.object(config, "DATA_DIR", Path(temp)), \
                patch.object(config, "update", side_effect=lambda cfg, **kw: cfg.update(kw)):
            widget_themes.install(config.DATA_DIR, widget_themes.read(widget_themes.CATALOG, "glass"))
            root = tk.Tk()
            self.addCleanup(root.destroy)
            root.overrideredirect(True)
            root.attributes("-alpha", 0)
            widget = DesktopWidget(dict(config.DEFAULTS, widget_theme="glass"), None, None, "")
            widget._tk, widget._root = tk, root
            widget._container = tk.Frame(root)
            widget._container.pack(fill="both", expand=True)
            widget._build_ui()
            widget._place_window()
            with patch.object(widget, "_apply_opacity"):
                widget._apply_win32_chrome()
                for compact in (True, False):
                    widget._toggle_compact()
                    root.update()
                    self.assertEqual(widget.cfg["widget_compact"], compact)
                    box = wintypes.RECT()
                    hwnd = wintypes.HWND(_get_hwnd(root))
                    self.assertTrue(winapi.user32.GetWindowRgnBox(hwnd, ctypes.byref(box)))
                    self.assertEqual((box.right, box.bottom), (root.winfo_width(), root.winfo_height()))
            button = widget._dash_btn_label
            with patch("wellbeing.widget.webbrowser.open") as opened:
                for x, y in [(0, 0), (button.winfo_width() // 2, button.winfo_height() // 2)]:
                    button.event_generate("<ButtonPress-1>", x=x, y=y)
                    button.event_generate("<ButtonRelease-1>", x=x, y=y)
                    self.assertEqual(opened.call_count, int(x > 0))

    def test_installed_packs_fit_in_both_layouts(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(config, "DATA_DIR", Path(temp)):
            for pack in widget_themes.gallery(config.DATA_DIR):
                pack = widget_themes.read(widget_themes.CATALOG, pack["id"])
                widget_themes.install(config.DATA_DIR, pack)
                for dpi in (96, 120, 144, 192):
                    with self.subTest(theme=pack["id"], dpi=dpi):
                        root = tk.Tk()
                        try:
                            root.overrideredirect(True)
                            root.attributes("-alpha", 0)
                            root.tk.call("tk", "scaling", dpi / 72)
                            widget = DesktopWidget(dict(config.DEFAULTS, widget_theme=pack["id"]), None, None, "")
                            widget._tk, widget._root = tk, root
                            widget._container = tk.Frame(root)
                            widget._container.pack(fill="both", expand=True)
                            for compact in (False, True):
                                widget.cfg["widget_compact"] = compact
                                widget._build_ui()
                                widget._place_window()
                                for status in ("active", "offline"):
                                    widget._paint(dict(status=status, total=86340, paused=False,
                                                       apps=[dict(name="Very long document editor", seconds=3600)]))
                                    root.update()
                                    self.check_children(widget._container)
                                self.assertEqual(widget._palette["name"], pack["id"])
                        finally:
                            root.destroy()

    def test_layout(self):
        for dpi in (96, 120, 144, 168, 192):
            for theme in ("dark", "light"):
                with self.subTest(dpi=dpi, theme=theme):
                    root = tk.Tk()
                    try:
                        root.overrideredirect(True)
                        root.attributes("-alpha", 0)
                        root.tk.call("tk", "scaling", dpi / 72)
                        widget = DesktopWidget(dict(config.DEFAULTS, widget_theme=theme), None, None, "")
                        widget._tk, widget._root = tk, root
                        widget._container = tk.Frame(root)
                        widget._container.pack(fill="both", expand=True)
                        for compact in (False, True):
                            widget.cfg["widget_compact"] = compact
                            widget._build_ui()
                            widget._place_window()
                            root.update()
                            size = (root.winfo_width(), root.winfo_height())
                            # Verify steady dimensions across 0, 1, 3, long/Unicode names, and 23h 59m
                            cases = [
                                (3, "W" * 40, 86340, False),
                                (0, "", 0, False),
                                (1, "日本語エディタ 🚀 Café Edition", 86340, True),
                                (3, "Very Long Creative Studio Pro Application", 449940, False),
                            ]
                            for count, label, total, paused in cases:
                                apps = [dict(name=label, seconds=min(total, 86340))] * count
                                if count:
                                    apps[0]["icon"] = logos.fallback("app", "Spotify")
                                payload = dict(
                                    status="paused" if paused else ("active" if count else "starting"),
                                    current_app=label if count else "",
                                    total=total,
                                    apps=apps,
                                    paused=paused,
                                )
                                widget._paint(payload)
                                root.update()
                                self.assertEqual(size, (root.winfo_width(), root.winfo_height()))
                                self.check_children(widget._container)
                                if not compact:
                                    if count:
                                        self.assertIsNotNone(widget._app_rows[0][1].logo)
                                    self.assertTrue(widget._dash_btn_label.winfo_ismapped())
                                    self.assertTrue(widget._pause_btn_label.winfo_ismapped())
                                    for item in widget._hero_canvas.find_withtag("all"):
                                        if widget._hero_canvas.type(item) == "text":
                                            _, _, right, _ = widget._hero_canvas.bbox(item)
                                            self.assertLessEqual(right, widget._hero_w - widget._hero_pad_x + 2, f"Hero text overflow at dpi={dpi}")
                                    for _, _, name, duration in widget._app_rows[:count]:
                                        self.assertTrue(duration.winfo_ismapped())
                                        if total == 86340:
                                            self.assertEqual(duration.cget("text"), "23h 59m")
                                        self.assertTrue(name.cget("text").endswith("\u2026"))
                                else:
                                    self.assertTrue(widget._pause_btn_canvas.winfo_ismapped())
                                    # Verify compact duration readout stays inside allocated text width.
                                    for item in widget._compact_readout.find_withtag("all"):
                                        if widget._compact_readout.type(item) == "text":
                                            _, _, right, _ = widget._compact_readout.bbox(item)
                                            self.assertLessEqual(right, widget._compact_text_w + 2)
                            # Confirm redundant _paint call with identical payload is skipped.
                            key_before = widget._paint_key
                            widget._paint(payload)
                            self.assertEqual(widget._paint_key, key_before)
                    finally:
                        root.destroy()

    def test_visual_assets_and_caching(self):
        self.assertEqual(_duration_parts(26340), [("7", "h"), ("19", "m")])
        self.assertEqual(_duration_parts(0), [("0", "m")])
        self.assertEqual(_duration_parts(45), [("45", "s")])
        for pal in (LIGHT, DARK):
            self.assertEqual(render_hero_card(264, 124, 20, pal, paused=False).size, (264, 124))
            self.assertEqual(render_hero_card(264, 124, 20, pal, paused=True).size, (264, 124))
            self.assertEqual(render_pill_button(120, 36, 12, pal["bg"], pal["accent"]).size, (120, 36))
            self.assertEqual(render_progress_bar(180, 5, 0.6, pal["track"], pal["accent"], pal["bg"]).size, (180, 5))
            for kind in ("monitor", "grid", "collapse", "expand", "close", "pause", "play", "open", "arrow", "dot", "halo_dot"):
                self.assertEqual(render_vector_icon(20, kind, pal["ink"], pal["bg"]).size, (20, 20))

    def test_theme_toggle_preserves_controls(self):
        root = tk.Tk()
        try:
            root.overrideredirect(True)
            root.attributes("-alpha", 0)
            widget = DesktopWidget(dict(config.DEFAULTS, widget_theme="dark"), None, None, "")
            widget._tk, widget._root = tk, root
            widget._container = tk.Frame(root)
            widget._container.pack(fill="both", expand=True)
            widget._build_ui()
            widget._paint(dict(status="active", current_app="Brave", total=3600,
                               apps=[dict(name="Brave", seconds=3600)], paused=False))
            root.update()
            dark_size = (root.winfo_width(), root.winfo_height())
            with patch("wellbeing.config.update", side_effect=lambda c, **kw: c.update(kw)):
                widget._set_theme("light")
            root.update()
            self.assertEqual(dark_size, (root.winfo_width(), root.winfo_height()))
            self.assertEqual(widget._palette["name"], "light")
        finally:
            root.destroy()

    def check_children(self, parent):
        for child in parent.winfo_children():
            if not child.winfo_manager():
                continue
            self.assertTrue(child.winfo_ismapped(), str(child))
            if isinstance(child, (tk.Label, tk.Canvas)):
                self.assertGreaterEqual(child.winfo_width(), child.winfo_reqwidth(), str(child))
                self.assertGreaterEqual(child.winfo_height(), child.winfo_reqheight(), str(child))
            self.check_children(child)

    def test_monitor_bounds(self):
        widget = DesktopWidget({}, None, None, "")
        with patch("wellbeing.winapi.get_work_area", return_value=(-1920, 0, 0, 1040)):
            self.assertEqual(widget._clamp_position(-50, 980, 296, 405), (-296, 635))
            self.assertEqual(widget._clamp_position(-2000, -20, 296, 405), (-1920, 0))
