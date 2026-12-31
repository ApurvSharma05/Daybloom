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
    _duration_parts,
    _get_hwnd,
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

    def test_legacy_compact_flag_maps_once_and_stays_synced(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            cfg_path = root / "config.json"
            with patch.multiple(config, DATA_DIR=root, CONFIG_PATH=cfg_path):
                cfg_path.write_text('{"widget_compact": false}', encoding="utf-8")
                loaded = config.load()
                self.assertEqual(loaded["widget_layout"], "detailed")
                cfg_path.write_text('{"widget_compact": true}', encoding="utf-8")
                self.assertEqual(config.load()["widget_layout"], "compact")
                cfg_path.write_text('{"widget_compact": false, "widget_layout": "minimal"}', encoding="utf-8")
                self.assertEqual(config.load()["widget_layout"], "minimal")
                with self.assertRaises(ValueError):
                    config._check_local({**config.DEFAULTS, "widget_layout": "floating"})

    def test_glass_region_and_controls_after_expanding(self):
        from wellbeing import winapi
        with tempfile.TemporaryDirectory() as temp, patch.object(config, "DATA_DIR", Path(temp)), \
                patch.object(config, "update", side_effect=lambda cfg, **kw: cfg.update(kw)):
            widget_themes.install(config.DATA_DIR, widget_themes.read(widget_themes.CATALOG, "glass"))
            root = tk.Tk()
            self.addCleanup(root.destroy)
            root.overrideredirect(True)
            root.attributes("-alpha", 0)
            widget = DesktopWidget(dict(config.DEFAULTS, widget_theme="glass", widget_layout="detailed"), None, None, "")
            widget._tk, widget._root = tk, root
            widget._container = tk.Frame(root)
            widget._container.pack(fill="both", expand=True)
            widget._build_ui()
            widget._place_window()
            with patch.object(widget, "_apply_opacity"):
                widget._apply_win32_chrome()
                for layout in ("minimal", "compact", "detailed"):
                    widget._set_layout(layout)
                    root.update()
                    self.assertEqual(widget.cfg["widget_layout"], layout)
                    self.assertEqual(widget.cfg["widget_compact"], layout != "detailed")
                    box = wintypes.RECT()
                    hwnd = wintypes.HWND(_get_hwnd(root))
                    self.assertTrue(winapi.user32.GetWindowRgnBox(hwnd, ctypes.byref(box)))
                    self.assertEqual((box.right, box.bottom), (root.winfo_width(), root.winfo_height()))
            button = widget._dash_btn_label
            with patch("wellbeing.widget.webbrowser.open") as opened:
                for x, y in [(-2, -2), (button.winfo_width() // 2, button.winfo_height() // 2)]:
                    button.event_generate("<ButtonPress-1>", x=x, y=y)
                    button.event_generate("<ButtonRelease-1>", x=x, y=y)
                    self.assertEqual(opened.call_count, int(x > 0))

    def test_installed_packs_fit_in_all_layouts(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(config, "DATA_DIR", Path(temp)):
            for pack in widget_themes.gallery(config.DATA_DIR):
                pack = widget_themes.read(widget_themes.CATALOG, pack["id"])
                widget_themes.install(config.DATA_DIR, pack)
                for dpi in (96, 120, 144, 168):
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
                            for layout in ("minimal", "compact", "detailed"):
                                widget.cfg["widget_layout"] = layout
                                widget._build_ui()
                                widget._place_window()
                                for status in ("active", "offline"):
                                    widget._paint(dict(status=status, current_app="Very long document editor",
                                                       total=86340, paused=False,
                                                       apps=[dict(name="Very long document editor", seconds=3600)]))
                                    root.update()
                                    self.check_children(widget._container)
                                self.assertEqual(widget._palette["name"], pack["id"])
                        finally:
                            root.destroy()

    def test_compact_contextual_controls_and_privacy(self):
        root = tk.Tk()
        try:
            root.overrideredirect(True)
            root.attributes("-alpha", 0)
            widget = DesktopWidget(dict(config.DEFAULTS, widget_theme="dark", widget_layout="compact"), None, None, "")
            widget._tk, widget._root = tk, root
            widget._container = tk.Frame(root)
            widget._container.pack(fill="both", expand=True)
            widget._build_ui()
            widget._place_window()
            root.update()
            base_size = (root.winfo_width(), root.winfo_height())

            active = dict(status="active", current_app="Brave", total=36600, paused=False,
                          apps=[dict(name="Brave", seconds=36600)])
            widget._paint(active)
            root.update()
            self.assertEqual(widget._pause_btn_canvas.find_all(), ())
            self.assertEqual(widget._dash_btn_canvas.find_all(), ())

            widget._hovered = True
            widget._sync_contextual_controls()
            root.update()
            self.assertTrue(widget._pause_btn_canvas.find_all())
            self.assertTrue(widget._dash_btn_canvas.find_all())
            self.assertEqual((root.winfo_width(), root.winfo_height()), base_size)

            widget._hovered = False
            widget._sync_contextual_controls()
            self.assertEqual(widget._pause_btn_canvas.find_all(), ())

            # Keyboard focus reveals both controls cleanly.
            widget._focused_controls.add(widget._pause_btn_canvas)
            widget._sync_contextual_controls()
            self.assertTrue(widget._pause_btn_canvas.find_all())
            self.assertTrue(widget._dash_btn_canvas.find_all())
            widget._focused_controls.clear()

            # Paused keeps Resume visible even without hover/focus, and hides previous app name.
            widget._paint(dict(status="paused", current_app="SecretApp", total=36600, paused=True,
                               apps=[dict(name="Brave", seconds=36600)]))
            root.update()
            self.assertTrue(widget._pause_btn_canvas.find_all())
            self.assertEqual(widget._pause_btn_canvas._icon_kind, "play")
            self.assertEqual(widget._dash_btn_canvas.find_all(), ())
            self.assertEqual(widget._status_text.cget("text"), "Paused")
            self.assertEqual((root.winfo_width(), root.winfo_height()), base_size)

            # Locked, idle, excluded, and offline never expose previous app name.
            for state, expected in (("idle", "Away"), ("locked", "Locked"),
                                    ("excluded", "Excluded"), ("offline", "Offline")):
                widget._paint(dict(status=state, current_app="SecretApp", total=36600, paused=False,
                                   apps=[dict(name="Brave", seconds=36600)]))
                root.update()
                self.assertEqual(widget._status_text.cget("text"), expected)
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
                        for layout in ("minimal", "compact", "detailed"):
                            widget.cfg["widget_layout"] = layout
                            widget._build_ui()
                            widget._place_window()
                            root.update()
                            size = (root.winfo_width(), root.winfo_height())
                            cases = [
                                (3, "W" * 40, 86340, False),
                                (0, "", 0, False),
                                (1, "日本語エディタ 🚀 Café Edition", 36000, True),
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
                                wheel = widget._hero_canvas if layout == "detailed" else widget._small_ring
                                self.assertEqual(len(wheel.find_withtag("wheel")), 1)
                                if layout == "detailed":
                                    if count:
                                        self.assertIsNotNone(widget._app_rows[0][1].logo)
                                    self.assertTrue(widget._dash_btn_label.winfo_ismapped())
                                    self.assertTrue(widget._pause_btn_label.winfo_ismapped())
                                    wheel_right = wheel.bbox("wheel")[2]
                                    for item in widget._hero_canvas.find_withtag("all"):
                                        if widget._hero_canvas.type(item) == "text":
                                            left, _, right, _ = widget._hero_canvas.bbox(item)
                                            self.assertGreaterEqual(left, wheel_right, f"Text overlaps wheel at dpi={dpi}")
                                            self.assertLessEqual(right, widget._hero_w, f"Text clips right edge at dpi={dpi}")
                                    for _, _, name, duration in widget._app_rows[:count]:
                                        self.assertTrue(duration.winfo_ismapped())
                                        if total == 86340:
                                            self.assertEqual(duration.cget("text"), "23h 59m")
                                        self.assertTrue(name.cget("text").endswith("\u2026"))
                                else:
                                    for item in widget._compact_readout.find_withtag("all"):
                                        if widget._compact_readout.type(item) == "text":
                                            _, _, right, _ = widget._compact_readout.bbox(item)
                                            self.assertLessEqual(right, widget._compact_text_w + 2)
                                    if layout == "compact":
                                        self.assertTrue(widget._pause_btn_canvas.winfo_ismapped())
                                        self.assertTrue(widget._dash_btn_canvas.winfo_ismapped())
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
            for kind in ("monitor", "collapse", "close", "pause", "play", "open", "arrow", "dot"):
                self.assertEqual(render_vector_icon(20, kind, pal["ink"], pal["bg"]).size, (20, 20))

    def test_theme_toggle_preserves_controls(self):
        root = tk.Tk()
        try:
            root.overrideredirect(True)
            root.attributes("-alpha", 0)
            widget = DesktopWidget(dict(config.DEFAULTS, widget_theme="dark", widget_layout="detailed"), None, None, "")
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
