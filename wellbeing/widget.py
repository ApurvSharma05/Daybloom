"""Floating, 100% local Windows desktop widget for Daybloom."""
import base64
import ctypes
from io import BytesIO
import json
import math
import queue
import sys
import tkinter.font as tkfont
import urllib.request
import webbrowser

from PIL import Image, ImageDraw, ImageTk

from . import PRODUCT_NAME, config, logos, widget_themes

LIGHT = {
    "name": "light",
    "bg": "#ffffff",
    "page": "#f1f6f4",
    "surface": "#ffffff",
    "surface_hover": "#e7f3ef",
    "surface_press": "#d4ebe3",
    "border": "#dce7e3",
    "line_soft": "#ebf2ef",
    "ink": "#182b2a",
    "muted": "#536966",
    "track": "#e9efed",
    "soft": "#e7f3ef",
    "btn_bg": "#eef4f2",
    "btn_hover": "#dfece7",
    "btn_press": "#cfe2db",
    "btn_border": "#dce7e3",
    "accent": "#066957",
    "accent_hover": "#065546",
    "accent_press": "#054739",
    "accent_tint": "#066957",
    "accent_text": "#ffffff",
    "hero_bg": "#f3f9f7",
    "hero_ink": "#143932",
    "hero_muted": "#45635d",
    "hero_stops": ("#f0f9f6", "#e6f5ef", "#dbede6"),
    "hero_paused_stops": ("#f2f5f4", "#ecefef", "#e5ebe9"),
    "ok": "#087a62",
    "idle": "#b57413",
    "paused": "#667a77",
    "error": "#b33a47",
    "series": ["#229e84", "#5096de", "#ee9460", "#dfb343", "#d66b78", "#72b4c2"],
    "other": "#b5c7c5",
}

DARK = {
    "name": "dark",
    "bg": "#182021",
    "page": "#101617",
    "surface": "#182021",
    "surface_hover": "#233331",
    "surface_press": "#2d423f",
    "border": "#2a3839",
    "line_soft": "#222e2f",
    "ink": "#edf5f3",
    "muted": "#9cb1af",
    "track": "#263334",
    "soft": "#233331",
    "btn_bg": "#222d2e",
    "btn_hover": "#2c3c3c",
    "btn_press": "#354848",
    "btn_border": "#2a3839",
    "accent": "#0d7563",
    "accent_hover": "#108571",
    "accent_press": "#095c4e",
    "accent_tint": "#7fdcc1",
    "accent_text": "#ffffff",
    "hero_bg": "#1e2a2a",
    "hero_ink": "#edf5f3",
    "hero_muted": "#a8bfbb",
    "hero_stops": ("#1d2a2a", "#203130", "#233735"),
    "hero_paused_stops": ("#1e2627", "#212a2b", "#242e2f"),
    "ok": "#66e8bb",
    "idle": "#e8b366",
    "paused": "#9cb1af",
    "error": "#ff9799",
    "series": ["#68d6b7", "#7eb8f9", "#ffa67e", "#f6ce70", "#f88e97", "#82cedd"],
    "other": "#577071",
}

LAYOUTS = ("minimal", "compact", "detailed")
LAYOUT_LABELS = {"minimal": "Minimal", "compact": "Compact", "detailed": "Detailed"}
_PRIVATE_LABELS = {"private browsing", "incognito", "inprivate"}


def _hex_rgb(color):
    c = color.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def _mix(hex_a, hex_b, weight_a):
    """Equivalent to CSS color-mix(in srgb, hex_a weight_a, hex_b)."""
    ra, ga, ba = _hex_rgb(hex_a)
    rb, gb, bb = _hex_rgb(hex_b)
    w = max(0.0, min(1.0, weight_a))
    r = round(ra * w + rb * (1.0 - w))
    g = round(ga * w + gb * (1.0 - w))
    b = round(ba * w + bb * (1.0 - w))
    return f"#{r:02x}{g:02x}{b:02x}"


def _lerp_rgba(c0, c1, t):
    return tuple(round(c0[i] + (c1[i] - c0[i]) * t) for i in range(4))


def fmt_duration(seconds):
    s = int(round(max(0, seconds)))
    if s < 60:
        return f"{s}s" if s else "0m"
    h, rem = divmod(s, 3600)
    m = rem // 60
    return f"{h}h {m}m" if h else f"{m}m"


def truncate(text, max_chars=18):
    if len(text) <= max_chars:
        return text
    return text[: max_chars - 1].rstrip() + "\u2026"


def _clean_text(text):
    return " ".join(str(text or "").splitlines()).strip()


def _fit_text(text, font, max_width):
    """Fit text strictly inside max_width pixels using actual Tk font metrics."""
    text = _clean_text(text)
    if max_width <= 0 or not text:
        return ""
    if font.measure(text) <= max_width:
        return text
    ell = "\u2026"
    if font.measure(ell) > max_width:
        return ""
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        candidate = text[:mid].rstrip() + ell
        if font.measure(candidate) <= max_width:
            lo = mid
        else:
            hi = mid - 1
    return text[:lo].rstrip() + ell if lo > 0 else ell


def _fit_label(label, text, width):
    """Keep the longest prefix that fits the actual Tk font, including padding."""
    text = _clean_text(text)
    label.configure(text=text)
    if width <= 0:
        label.configure(text="")
        return
    if label.winfo_reqwidth() <= width:
        return
    ell = "\u2026"
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        label.configure(text=text[:mid].rstrip() + ell)
        if label.winfo_reqwidth() <= width:
            lo = mid
        else:
            hi = mid - 1
    label.configure(text=text[:lo].rstrip() + ell if lo > 0 else ell)


def _linear_gradient(size, stops, angle_deg=128.0):
    """Render a subtle 3-stop linear gradient RGBA image."""
    w, h = max(1, size[0]), max(1, size[1])
    gw, gh = min(w, 160), min(h, 120)
    rad = math.radians(angle_deg)
    dx, dy = math.cos(rad), math.sin(rad)
    corners = [(0, 0), (gw, 0), (0, gh), (gw, gh)]
    projs = [x * dx + y * dy for x, y in corners]
    pmin, pmax = min(projs), max(projs)
    span = max(1e-6, pmax - pmin)
    c0 = _hex_rgb(stops[0]) + (255,)
    c1 = _hex_rgb(stops[1]) + (255,)
    c2 = _hex_rgb(stops[2]) + (255,)

    pixels = bytearray(gw * gh * 4)
    idx = 0
    for y in range(gh):
        yd = y * dy
        for x in range(gw):
            t = max(0.0, min(1.0, ((x * dx + yd) - pmin) / span))
            rgba = _lerp_rgba(c0, c1, t / 0.5) if t <= 0.5 else _lerp_rgba(c1, c2, (t - 0.5) / 0.5)
            pixels[idx:idx + 4] = bytes(rgba)
            idx += 4
    grad = Image.frombytes("RGBA", (gw, gh), bytes(pixels))
    return grad.resize((w, h), Image.Resampling.BICUBIC)


def _rounded_mask(size, radius, ss=4):
    w, h = max(1, size[0]), max(1, size[1])
    mask = Image.new("L", (w * ss, h * ss), 0)
    d = ImageDraw.Draw(mask)
    r = min(radius, min(w, h) / 2.0)
    d.rounded_rectangle((0, 0, w * ss - 1, h * ss - 1), radius=round(r * ss), fill=255)
    return mask.resize((w, h), Image.Resampling.LANCZOS)


def _glass_surface(face, radius, background, border_alpha=24):
    """Quiet frosted surface with a restrained hairline edge — no harsh white rim or halo."""
    w, h = face.size
    radius = min(radius, min(w, h) / 2.0)
    mask = _rounded_mask((w, h), radius, ss=4)
    out = Image.new("RGBA", (w, h), _hex_rgb(background) + (255,))
    base = face.convert("RGBA")
    if border_alpha > 0 and w > 4 and h > 4:
        ss = 2
        edge = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
        ed = ImageDraw.Draw(edge)
        ed.rounded_rectangle(
            (0, 0, w * ss - 1, h * ss - 1),
            radius=round(radius * ss),
            outline=(255, 255, 255, border_alpha),
            width=ss,
        )
        base = Image.alpha_composite(base, edge.resize((w, h), Image.Resampling.LANCZOS))
    out.paste(base, (0, 0), mask)
    return out


def render_hero_card(width, height, radius, palette, paused=False):
    bg_rgba = _hex_rgb(palette["bg"]) + (255,)
    stops = palette["hero_paused_stops"] if paused else palette["hero_stops"]
    card = _linear_gradient((width, height), stops, angle_deg=128.0)
    if palette.get("glass"):
        return _glass_surface(card, radius, palette["bg"], border_alpha=20)
    mask = _rounded_mask((width, height), radius)
    out = Image.new("RGBA", (width, height), bg_rgba)
    out.paste(card, (0, 0), mask)
    return out


def render_pill_button(width, height, radius, bg, fill):
    """Render a crisp 4x supersampled rounded button background."""
    ss = 4
    w, h = max(1, int(width)), max(1, int(height))
    W, H = w * ss, h * ss
    img = Image.new("RGBA", (W, H), _hex_rgb(bg) + (255,))
    draw = ImageDraw.Draw(img)
    r = min(radius, min(w, h) / 2.0)
    draw.rounded_rectangle((0, 0, W - 1, H - 1), radius=round(r * ss), fill=_hex_rgb(fill) + (255,))
    return img.resize((w, h), Image.Resampling.LANCZOS)


def render_progress_bar(width, height, ratio, track_hex, fill_hex, bg_hex):
    """Render a crisp supersampled rounded track + proportional progress pill."""
    ss = 4
    w, h = max(8, int(width)), max(3, int(height))
    W, H = w * ss, h * ss
    img = Image.new("RGBA", (W, H), _hex_rgb(bg_hex) + (255,))
    draw = ImageDraw.Draw(img)
    rad = H // 2
    draw.rounded_rectangle((0, 0, W - 1, H - 1), radius=rad, fill=_hex_rgb(track_hex) + (255,))
    r = max(0.0, min(1.0, float(ratio)))
    if r > 0.0:
        fw = min(W, max(H, round(W * r)))
        draw.rounded_rectangle((0, 0, fw - 1, H - 1), radius=rad, fill=_hex_rgb(fill_hex) + (255,))
    return img.resize((w, h), Image.Resampling.LANCZOS)


def render_app_badge_bg(size, radius, fill_hex, bg_hex):
    """Render a rounded pastel app icon badge matching .badge in app.css."""
    return render_pill_button(size, size, radius, bg_hex, fill_hex)


def render_vector_icon(size, kind, color_hex, bg_hex=None, hover_hex=None, radius=None, stroke_scale=1.0):
    """Render crisp 4x supersampled stroke icons matching dashboard SVG weight."""
    ss = 4
    S = max(8, int(size)) * ss
    base = (_hex_rgb(bg_hex) + (255,)) if bg_hex else (0, 0, 0, 0)
    img = Image.new("RGBA", (S, S), base)
    draw = ImageDraw.Draw(img)
    if hover_hex:
        r = round((radius if radius is not None else size * 0.30) * ss)
        draw.rounded_rectangle((0, 0, S - 1, S - 1), radius=r, fill=_hex_rgb(hover_hex) + (255,))

    col = _hex_rgb(color_hex) + (255,)
    sw = max(2, round(S * 0.082 * stroke_scale))

    def line(x0, y0, x1, y1, width=sw):
        p0, p1 = (x0 * S, y0 * S), (x1 * S, y1 * S)
        draw.line((p0, p1), fill=col, width=width)
        rr = width / 2.0
        for px, py in (p0, p1):
            draw.ellipse((px - rr, py - rr, px + rr, py + rr), fill=col)

    def round_box(x0, y0, x1, y1, r=0.12, width=sw):
        draw.rounded_rectangle((x0 * S, y0 * S, x1 * S, y1 * S),
                               radius=round(r * S), outline=col, width=width)

    if kind == "monitor":
        round_box(0.08, 0.16, 0.92, 0.72, r=0.14)
        line(0.34, 0.86, 0.66, 0.86)
        line(0.50, 0.73, 0.50, 0.86)
    elif kind == "collapse":
        line(0.28, 0.54, 0.72, 0.54)
    elif kind == "close":
        line(0.30, 0.30, 0.70, 0.70)
        line(0.70, 0.30, 0.30, 0.70)
    elif kind == "pause":
        pw = max(3, round(S * 0.115))
        line(0.37, 0.28, 0.37, 0.72, width=pw)
        line(0.63, 0.28, 0.63, 0.72, width=pw)
    elif kind == "play":
        pts = [(0.35 * S, 0.26 * S), (0.73 * S, 0.50 * S), (0.35 * S, 0.74 * S)]
        draw.polygon(pts, fill=col)
    elif kind == "open":
        line(0.28, 0.72, 0.72, 0.28)
        line(0.43, 0.28, 0.72, 0.28)
        line(0.72, 0.28, 0.72, 0.57)
    elif kind == "arrow":
        line(0.20, 0.50, 0.80, 0.50)
        line(0.56, 0.26, 0.80, 0.50)
        line(0.56, 0.74, 0.80, 0.50)
    elif kind == "dot":
        draw.ellipse((0.20 * S, 0.20 * S, 0.80 * S, 0.80 * S), fill=col)
    return img.resize((size, size), Image.Resampling.LANCZOS)


def render_donut(size, thickness, total, apps, palette, paused=False):
    """Render smooth supersampled app shares, including usage outside top apps."""
    scale = 4
    S = max(8, int(size)) * scale
    T = max(2, int(round(thickness * scale)))
    pad = max(2, scale)
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    box = (pad, pad, S - pad, S - pad)

    draw.arc(box, 0, 360, fill=palette["track"], width=T)

    if total and total > 0 and apps:
        parts = [a for a in apps[:6] if a["seconds"] > 0]
        rest = total - sum(a["seconds"] for a in parts)
        if rest > 0.001:
            parts.append({"name": "Other", "seconds": rest, "other": True})
        gap = 3.2 if len(parts) > 1 else 0.0
        angle = -90.0
        for idx, part in enumerate(parts):
            sweep = min(270 - angle, max(0, part["seconds"] / total * 360.0))
            span = max(0.0, sweep - gap)
            if span >= 0.8:
                color = palette["other"] if (paused or part.get("other")) else palette["series"][idx % len(palette["series"])]
                draw.arc(box, angle, angle + span, fill=color, width=T)
            angle += sweep

    return img.resize((max(8, int(size)), max(8, int(size))), Image.Resampling.LANCZOS)


def _decode_logo(uri, target_px):
    if not (isinstance(uri, str) and uri.startswith("data:image/png;base64,") and len(uri) < 24000):
        return None
    try:
        raw = base64.b64decode(uri.split(",", 1)[1], validate=True)
        with Image.open(BytesIO(raw), formats=["PNG"]) as image:
            if max(image.size) > 64:
                raise ValueError("Invalid icon dimensions")
            ratio = target_px / max(image.size)
            dims = tuple(max(1, round(x * ratio)) for x in image.size)
            return image.convert("RGBA").resize(dims, Image.Resampling.LANCZOS)
    except (ValueError, OSError, Image.DecompressionBombError):
        return None


def _get_hwnd(widget):
    """Get the real top-level Win32 HWND for a Tk window."""
    wid = widget.winfo_id()
    if sys.platform != "win32":
        return wid
    try:
        get_parent = ctypes.windll.user32.GetParent
        get_parent.argtypes = [ctypes.c_void_p]
        get_parent.restype = ctypes.c_void_p
        parent = get_parent(wid)
        return parent or wid
    except Exception:
        return wid


def _resolve_palette(theme_pref):
    if theme_pref == "dark":
        return DARK
    if theme_pref == "light":
        return LIGHT
    pack = widget_themes.installed(config.DATA_DIR, theme_pref)
    if pack is not None:
        dark = widget_themes.luminance(pack["surface"]) < .2
        palette = dict(DARK if dark else LIGHT)
        surface, hover, accent = pack["surface"], pack["hover"], pack["accent"]
        text = "#ffffff" if widget_themes.contrast(accent, "#ffffff") >= 4.5 else "#101018"
        line_soft = _mix(hover, surface, .55)
        palette.update(
            name=pack["id"],
            bg=surface,
            page=surface,
            surface=surface,
            surface_hover=hover,
            surface_press=_mix(hover, pack["border"], .55),
            border=pack["border"],
            line_soft=line_soft,
            ink=pack["ink"],
            muted=pack["muted"],
            track=hover,
            soft=hover,
            btn_bg=hover,
            btn_hover=_mix(hover, pack["ink"], .90),
            btn_press=_mix(hover, pack["border"], .55),
            btn_border=line_soft,
            accent=accent,
            accent_hover=_mix(accent, "#ffffff" if dark else "#000000", .88),
            accent_press=_mix(accent, "#ffffff" if dark else "#000000", .76),
            accent_tint=accent,
            accent_text=text,
            hero_bg=_mix(pack["hero"][1], surface, .80),
            hero_ink=pack["ink"],
            hero_muted=pack["muted"],
            hero_stops=tuple(pack["hero"]),
            hero_paused_stops=(surface, line_soft, surface),
            glass=pack["glass"],
            ok=pack["muted"],
            series=[accent, *palette["series"][1:]],
        )
        if pack["glass"]:
            palette.update(
                muted="#cbd8e6",
                accent="#2575dc",
                accent_hover="#3183ee",
                accent_press="#1b61bc",
                accent_tint="#87c5ff",
                accent_text="#ffffff",
                border="#2f4254",
                line_soft="#1c2a38",
                hero_bg="#101d2b",
                hero_muted="#bfd0e0",
                btn_bg="#1d2c3c",
                btn_hover="#283d52",
                btn_press="#152331",
                btn_border="#2a3e51",
                track="#223242",
                series=["#56b3ff", "#63e4c2", "#ffab85", "#f6ce70", "#f88e97", "#87c9e6"],
            )
        return palette
    if sys.platform == "win32":
        try:
            from . import winapi
            return DARK if winapi.is_dark_theme() else LIGHT
        except Exception:
            pass
    return DARK


def _duration_parts(seconds):
    """Split duration into (number, unit) pairs like [('7', 'h'), ('19', 'm')]."""
    text = fmt_duration(seconds)
    return [(part[:-1], part[-1]) for part in text.split(" ") if len(part) >= 2]


def _pick_fonts(root):
    fams = set(tkfont.families(root))
    body = "Segoe UI Variable Text" if "Segoe UI Variable Text" in fams else "Segoe UI"
    display = "Segoe UI Variable Display" if "Segoe UI Variable Display" in fams else body
    return body, display


class DesktopWidget:
    """Floating desktop widget with Minimal, Compact, and Detailed layouts."""

    REFRESH_MS = 3000

    def __init__(self, cfg, fetch_summary, set_paused, url, on_visibility_change=None):
        self.cfg = cfg
        self.fetch_summary = fetch_summary
        self.set_paused = set_paused
        self.url = url
        self.on_visibility_change = on_visibility_change
        self.quit_app = None

        self._visible = bool(cfg.get("show_widget", True))
        self._cmds = queue.Queue()
        self._stop_flag = False
        self._refresh_timer = None
        self._drag_origin = None
        self._last_data = None
        self._paint_key = None
        self._root = None
        self._palette = DARK
        self._pause_btn_canvas = None
        self._dash_btn_canvas = None
        self._pause_btn_label = None
        self._dash_btn_label = None
        self._win11_rounded = False
        self._glass_clip = False
        self._acrylic = False
        self._hovered = False
        self._focused_controls = set()
        self._hover_check_pending = False
        self._transparency = True
        self._photos = {}
        self._dynamic_photos = {}
        self._fonts = {}
        self._body_family = "Segoe UI"
        self._display_family = "Segoe UI"
        self._small_ring = None
        self._hero_canvas = None
        self._compact_readout = None
        self._compact_text_w = 0
        self._status_icon = None
        self._status_text = None
        self._status_width = 0
        self._app_rows = []
        self._row_bars = []
        self._corner_radius = 16
        self._is_paused_state = False

    def _layout(self):
        layout = self.cfg.get("widget_layout")
        if layout in LAYOUTS:
            return layout
        return "compact" if bool(self.cfg.get("widget_compact", False)) else "detailed"

    @property
    def visible(self):
        return self._visible

    def set_visible(self, show):
        show = bool(show)
        config.update(self.cfg, show_widget=show)
        self._visible = show
        self._cmds.put(("visible", show))
        if self.on_visibility_change:
            try:
                self.on_visibility_change(show)
            except Exception:
                pass

    def toggle_visible(self):
        self.set_visible(not self._visible)

    def request_refresh(self):
        self._cmds.put(("refresh", None))

    def set_theme(self, name, opacity):
        config.update(self.cfg, widget_theme=name, widget_opacity=opacity)
        self._cmds.put(("theme", None))

    def stop(self):
        self._stop_flag = True
        self._cmds.put(("stop", None))

    def run(self):
        import tkinter as tk

        if sys.platform == "win32":
            from . import winapi
            winapi.set_dpi_aware()
            self._win11_rounded = sys.getwindowsversion().build >= 22000

        self._tk = tk
        root = tk.Tk()
        self._root = root
        root.title(f"{PRODUCT_NAME} Widget")
        root.overrideredirect(True)
        try:
            root.attributes("-toolwindow", True)
        except tk.TclError:
            pass
        root.bind("<Enter>", self._schedule_hover_check, add=True)
        root.bind("<Leave>", self._schedule_hover_check, add=True)
        root.attributes("-topmost", bool(self.cfg.get("widget_always_on_top", False)))

        self._container = tk.Frame(root, bd=0, highlightthickness=0)
        self._container.pack(fill="both", expand=True)

        self._build_ui()
        self._place_window()
        self._apply_win32_chrome()

        if not self._visible:
            root.withdraw()

        self._refresh()
        self._poll_commands()
        root.mainloop()

    def _apply_win32_chrome(self):
        if sys.platform != "win32" or self._root is None:
            return
        from . import winapi
        hwnd = _get_hwnd(self._root)
        self._transparency = winapi.transparency_allowed()
        glass = self._palette.get("glass", False)
        border_col = None if glass else self._palette["border"]
        winapi.enable_rounded_corners(hwnd, native=not glass, border_color=border_col)
        if glass or self._glass_clip:
            diameter = 2 * self._px(self._corner_radius) if glass else 0
            self._glass_clip = winapi.clip_widget_corners(hwnd, diameter) and glass
        self._apply_opacity()
        if not self.cfg.get("widget_always_on_top", False):
            winapi.send_to_bottom(hwnd)

    def _dpi_scale(self):
        try:
            return max(1.0, self._root.winfo_fpixels("1i") / 96.0)
        except Exception:
            return 1.0

    def _px(self, logical):
        return max(1, int(round(logical * self._scale)))

    def _font(self, key, family, px_size, weight="normal"):
        f = tkfont.Font(root=self._root, family=family, size=-max(8, int(round(px_size))), weight=weight)
        self._fonts[key] = f
        return f

    def _cached_photo(self, key, factory):
        if key not in self._photos:
            if len(self._photos) > 160:
                self._photos.clear()
            self._photos[key] = ImageTk.PhotoImage(factory(), master=self._root)
        return self._photos[key]

    def _place_window(self, reset=False):
        root = self._root
        root.update_idletasks()
        w = root.winfo_reqwidth()
        h = root.winfo_reqheight()
        x, y = self._clamp_position(self.cfg.get("widget_x"), self.cfg.get("widget_y"), w, h, reset)
        root.geometry(f"{w}x{h}+{x}+{y}")
        root.update_idletasks()

    def _clamp_position(self, x, y, w, h, reset=False):
        default = reset or x is None or y is None
        if sys.platform == "win32":
            from . import winapi
            center = None if default else (int(x) + w // 2, int(y) + h // 2)
            left, top, right, bottom = winapi.get_work_area(center)
        else:
            left, top = 0, 0
            right, bottom = self._root.winfo_screenwidth(), self._root.winfo_screenheight()
        if default:
            margin = round(20 * self._dpi_scale())
            x, y = right - w - margin, bottom - h - margin
        return max(left, min(int(x), right - w)), max(top, min(int(y), bottom - h))

    def _clear_container(self):
        for child in self._container.winfo_children():
            child.destroy()
        self._dynamic_photos.clear()
        self._focused_controls.clear()

    def _bind_drag_and_menu(self, widget):
        widget.bind("<ButtonPress-1>", self._on_drag_start)
        widget.bind("<B1-Motion>", self._on_drag_move)
        widget.bind("<ButtonRelease-1>", self._on_drag_end)
        widget.bind("<Button-3>", self._show_menu)

    def _on_drag_start(self, event):
        self._drag_origin = (event.x_root - self._root.winfo_x(),
                             event.y_root - self._root.winfo_y())

    def _on_drag_move(self, event):
        if not self._drag_origin:
            return
        nx = event.x_root - self._drag_origin[0]
        ny = event.y_root - self._drag_origin[1]
        self._root.geometry(f"+{nx}+{ny}")

    def _on_drag_end(self, event):
        if not self._drag_origin:
            return
        self._drag_origin = None
        x, y = self._root.winfo_x(), self._root.winfo_y()
        x, y = self._clamp_position(x, y, self._root.winfo_width(), self._root.winfo_height())
        self._root.geometry(f"+{x}+{y}")
        config.update(self.cfg, widget_x=x, widget_y=y)

    def _open_dashboard(self):
        webbrowser.open(self.url)

    def _toggle_pause(self):
        paused = bool(self._last_data.get("paused")) if self._last_data else False
        try:
            self.set_paused(not paused)
        except Exception:
            pass
        self.request_refresh()

    def _set_layout(self, layout):
        if layout not in LAYOUTS:
            return
        config.update(self.cfg, widget_layout=layout, widget_compact=(layout != "detailed"))
        self._build_ui()
        self._place_window()
        self._apply_win32_chrome()
        if self._last_data:
            self._paint(self._last_data, force=True)

    def _toggle_compact(self):
        target = "compact" if self._layout() == "detailed" else "detailed"
        self._set_layout(target)

    def _toggle_topmost(self):
        val = not bool(self.cfg.get("widget_always_on_top", False))
        config.update(self.cfg, widget_always_on_top=val)
        self._root.attributes("-topmost", val)
        if not val:
            self._apply_win32_chrome()

    def _set_opacity(self, alpha):
        config.update(self.cfg, widget_opacity=float(alpha))
        self._apply_opacity()

    def _set_theme(self, theme_name):
        pack = widget_themes.installed(config.DATA_DIR, theme_name)
        config.update(self.cfg, widget_theme=theme_name, widget_opacity=pack["opacity"] if pack else .94)
        self._refresh_theme()

    def _refresh_theme(self):
        self._build_ui()
        self._place_window()
        self._apply_win32_chrome()
        if self._last_data:
            self._paint(self._last_data, force=True)

    def _apply_opacity(self):
        alpha = float(self.cfg.get("widget_opacity", .94))
        glass = self._palette.get("glass")
        if sys.platform == "win32" and (glass or self._acrylic):
            from . import winapi
            if self._root.attributes("-alpha") != 1:
                self._root.attributes("-alpha", 1)
            tint = min(.99, alpha + .045 * self._hovered) if self._transparency and glass and alpha < 1 else 0
            enabled = winapi.set_widget_backdrop(_get_hwnd(self._root), tint)
            self._acrylic = bool(tint and enabled)
            if glass:
                return
        self._root.attributes("-alpha", alpha if self._transparency else 1)

    def _controls_revealed(self):
        return bool(self._hovered or self._focused_controls)

    def _sync_contextual_controls(self):
        if self._layout() != "compact":
            return
        if self._pause_btn_canvas is not None:
            self._pause_btn_canvas._draw_state(self._pause_btn_canvas._btn_state)
        if self._dash_btn_canvas is not None:
            self._dash_btn_canvas._draw_state(self._dash_btn_canvas._btn_state)

    def _schedule_hover_check(self, _event=None):
        if self._hover_check_pending or self._root is None:
            return
        self._hover_check_pending = True
        self._root.after_idle(self._check_hover)

    def _check_hover(self):
        self._hover_check_pending = False
        if self._root is None:
            return
        try:
            x, y = self._root.winfo_pointerxy()
            x -= self._root.winfo_rootx()
            y -= self._root.winfo_rooty()
            hovered = 0 <= x < self._root.winfo_width() and 0 <= y < self._root.winfo_height()
        except Exception:
            return
        if hovered != self._hovered:
            self._hovered = hovered
            if self._palette.get("glass"):
                self._apply_opacity()
            self._sync_contextual_controls()

    def _reset_position(self):
        config.update(self.cfg, widget_x=None, widget_y=None)
        self._place_window(reset=True)

    def _show_menu(self, event):
        tk = self._tk
        p = _resolve_palette(self.cfg.get("widget_theme", "system"))
        menu = tk.Menu(self._root, tearoff=0, bg=p["bg"], fg=p["ink"],
                       activebackground=p["accent"], activeforeground=p["accent_text"],
                       bd=1, relief="flat")
        paused = bool(self._last_data.get("paused")) if self._last_data else False
        cur_layout = self._layout()
        topmost = bool(self.cfg.get("widget_always_on_top", False))
        cur_alpha = round(float(self.cfg.get("widget_opacity", 0.94)), 2)
        cur_theme = self.cfg.get("widget_theme", "system")

        menu.add_command(label="Open dashboard", command=self._open_dashboard)
        menu.add_command(label="Resume tracking" if paused else "Pause tracking",
                         command=self._toggle_pause)
        menu.add_separator()

        layout_menu = tk.Menu(menu, tearoff=0, bg=p["bg"], fg=p["ink"],
                              activebackground=p["accent"], activeforeground=p["accent_text"])
        for val in LAYOUTS:
            mark = "\u2713  " if cur_layout == val else "    "
            layout_menu.add_command(label=mark + LAYOUT_LABELS[val],
                                    command=lambda v=val: self._set_layout(v))
        menu.add_cascade(label="    Layout", menu=layout_menu)

        menu.add_command(label=("\u2713  " if topmost else "    ") + "Always on top",
                         command=self._toggle_topmost)

        op_menu = tk.Menu(menu, tearoff=0, bg=p["bg"], fg=p["ink"],
                          activebackground=p["accent"], activeforeground=p["accent_text"])
        for val, label in [(1.0, "100%"), (0.94, "94%"), (0.88, "88%"), (0.85, "85%"), (0.75, "75%")]:
            mark = "\u2713  " if abs(cur_alpha - val) < 0.02 else "    "
            op_menu.add_command(label=mark + label, command=lambda v=val: self._set_opacity(v))
        menu.add_cascade(label="    Opacity", menu=op_menu)

        th_menu = tk.Menu(menu, tearoff=0, bg=p["bg"], fg=p["ink"],
                          activebackground=p["accent"], activeforeground=p["accent_text"])
        themes = list(widget_themes.BUILT_IN.items())
        themes.extend((pack["id"], pack["name"]) for pack in widget_themes.gallery(config.DATA_DIR) if pack["installed"])
        for val, label in themes:
            mark = "\u2713  " if cur_theme == val else "    "
            th_menu.add_command(label=mark + label, command=lambda v=val: self._set_theme(v))
        th_menu.add_separator()
        th_menu.add_command(label="Browse theme packs\u2026",
                            command=lambda: webbrowser.open(self.url + "?widget-themes=1"))
        menu.add_cascade(label="    Theme", menu=th_menu)

        menu.add_separator()
        menu.add_command(label="    Reset position", command=self._reset_position)
        menu.add_command(label="    Hide widget", command=lambda: self.set_visible(False))
        try:
            if self.quit_app:
                menu.add_separator()
                menu.add_command(label=f"    Quit {PRODUCT_NAME}", command=self.quit_app)
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _bind_button(self, c, draw_state, cmd, contextual=False):
        c._draw_state = draw_state
        c._btn_state = "normal"
        draw_state("normal")
        down = False

        def inside(e):
            w, h = c.winfo_width(), c.winfo_height()
            return 0 <= e.x < w and 0 <= e.y < h

        def motion(e):
            state = ("press" if down else "hover") if inside(e) else "normal"
            if c._btn_state != state:
                draw_state(state)

        def press(e):
            nonlocal down
            down = inside(e)
            motion(e)

        def release(e):
            nonlocal down
            clicked = down and inside(e)
            down = False
            motion(e)
            if clicked:
                cmd()

        def focus_in(_e):
            if contextual:
                self._focused_controls.add(c)
                self._sync_contextual_controls()
            draw_state("hover")

        def focus_out(_e):
            if contextual:
                self._focused_controls.discard(c)
                self._sync_contextual_controls()
            else:
                draw_state("normal")

        c.configure(takefocus=True)
        c.bind("<Enter>", motion)
        c.bind("<Motion>", motion)
        c.bind("<FocusIn>", focus_in)
        c.bind("<FocusOut>", focus_out)
        c.bind("<Leave>", lambda e: draw_state("normal"))
        c.bind("<ButtonPress-1>", press)
        c.bind("<ButtonRelease-1>", release)
        c.bind("<Return>", lambda e: cmd())
        c.bind("<space>", lambda e: cmd())
        c.bind("<Button-3>", self._show_menu)
        return c

    def _make_icon_btn(self, parent, kind, cmd, p, btn_size, contextual=False, sticky_when=None):
        """Quiet borderless icon button with subtle hover pill and no harsh rims."""
        tk = self._tk
        c = tk.Canvas(parent, width=btn_size, height=btn_size, bg=p["bg"],
                      highlightthickness=0, bd=0, cursor="hand2")
        c._icon_kind = kind
        c._btn_size = btn_size
        c._btn_state = "normal"

        def draw_state(state):
            c._btn_state = state
            cur_kind = c._icon_kind
            sticky = bool(sticky_when and sticky_when())
            if contextual and not self._controls_revealed() and not sticky:
                c.delete("all")
                return
            hover_fill = None
            fg = p["accent_tint"] if sticky and state == "normal" else p["muted"]
            if state == "hover":
                hover_fill = p["surface_hover"]
                fg = p["ink"]
                if cur_kind == "close":
                    hover_fill = _mix("#d64550", p["bg"], 0.20)
                    fg = "#ff7d87" if widget_themes.luminance(p["bg"]) < 0.2 else "#b02632"
            elif state == "press":
                hover_fill = p["surface_press"]
                fg = p["ink"]
            key = ("icon_btn", p["name"], btn_size, cur_kind, fg, hover_fill)
            glyph_sz = max(12, round(btn_size * 0.62))

            def make_icon():
                base = Image.new("RGBA", (btn_size, btn_size), _hex_rgb(p["bg"]) + (255,))
                if hover_fill:
                    pill = render_pill_button(btn_size, btn_size, btn_size * 0.30, p["bg"], hover_fill)
                    base = pill
                glyph = render_vector_icon(glyph_sz, cur_kind, fg, stroke_scale=1.18)
                offset = (btn_size - glyph_sz) // 2
                base.alpha_composite(glyph, (offset, offset))
                return base

            photo = self._cached_photo(key, make_icon)
            c.delete("all")
            c.create_image(btn_size / 2, btn_size / 2, image=photo)

        return self._bind_button(c, draw_state, cmd, contextual=contextual)

    def _make_pill_button(self, parent, width, height, radius, kind, text, cmd, p, primary=False):
        """Render a clean rounded button with vector icon, hover, and pressed states."""
        tk = self._tk
        font = self._fonts["btn"]
        c = tk.Canvas(parent, width=width, height=height, bg=p["bg"],
                      highlightthickness=0, bd=0, cursor="hand2")
        c._btn_text = text
        c._btn_kind = kind
        c._btn_state = "normal"

        def draw_state(state):
            c._btn_state = state
            if primary:
                fill = {"normal": p["accent"], "hover": p["accent_hover"], "press": p["accent_press"]}[state]
                fg = p["accent_text"]
            else:
                fill = {"normal": p["btn_bg"], "hover": p["btn_hover"], "press": p["btn_press"]}[state]
                fg = p["ink"]
            key = ("pill_btn", p["name"], width, height, round(radius, 1), fill)
            bg_photo = self._cached_photo(
                key, lambda: render_pill_button(width, height, radius, p["bg"], fill)
            )
            c.delete("all")
            c.create_image(width / 2, height / 2, image=bg_photo)

            icon_sz = max(11, self._px(13))
            gap = self._px(5)
            label_text = _fit_text(c._btn_text, font, width - icon_sz - gap - self._px(12))
            text_w = font.measure(label_text)
            total_w = icon_sz + gap + text_w
            start_x = (width - total_w) / 2
            cy = height / 2

            icon_key = ("btn_icon", p["name"], icon_sz, c._btn_kind, fg, fill)
            icon_photo = self._cached_photo(
                icon_key, lambda: render_vector_icon(icon_sz, c._btn_kind, fg, stroke_scale=1.18)
            )
            if primary:
                c.create_text(start_x + text_w / 2, cy, text=label_text, fill=fg, font=font)
                c.create_image(start_x + text_w + gap + icon_sz / 2, cy, image=icon_photo)
            else:
                c.create_image(start_x + icon_sz / 2, cy, image=icon_photo)
                c.create_text(start_x + icon_sz + gap + text_w / 2, cy, text=label_text, fill=fg, font=font)

        return self._bind_button(c, draw_state, cmd)

    def _build_ui(self):
        self._clear_container()
        self._paint_key = None
        p = _resolve_palette(self.cfg.get("widget_theme", "system"))
        self._palette = p
        self._scale = self._dpi_scale()
        self._body_family, self._display_family = _pick_fonts(self._root)
        cache_sig = (p["name"], p["bg"], p["accent"], round(self._scale, 2))
        if getattr(self, "_cache_sig", None) != cache_sig:
            self._photos.clear()
            self._cache_sig = cache_sig

        s = self._scale
        self._fonts.clear()
        self._font("status_hdr", self._body_family, 11 * s, "bold")
        self._font("section", self._body_family, 11 * s, "bold")
        self._font("count", self._body_family, 10.5 * s, "normal")
        self._font("app_name", self._body_family, 11.5 * s, "normal")
        self._font("app_time", self._body_family, 11 * s, "bold")
        self._font("badge", self._display_family, 11 * s, "bold")
        self._font("badge_sm", self._display_family, 9.5 * s, "bold")
        self._font("empty_title", self._display_family, 11.5 * s, "bold")
        self._font("empty_sub", self._body_family, 10.5 * s, "normal")
        self._font("btn", self._body_family, 11.5 * s, "bold")
        self._font("compact_sub", self._body_family, 11 * s, "normal")
        self._font("minimal_sub", self._body_family, 10.5 * s, "normal")

        layout = self._layout()
        self._corner_radius = 18 if layout in ("minimal", "compact") else 16
        bw = 0 if self._win11_rounded or p.get("glass") else 1
        self._container.configure(bg=p["bg"], highlightbackground=p["border"],
                                  highlightcolor=p["border"], bd=0, highlightthickness=bw)

        self._small_ring = None
        self._hero_canvas = None
        self._compact_readout = None
        self._status_icon = None
        self._status_text = None
        self._pause_btn_canvas = None
        self._dash_btn_canvas = None
        self._pause_btn_label = None
        self._dash_btn_label = None
        self._app_rows = []
        self._row_bars = []

        if layout == "minimal":
            self._build_minimal(p)
        elif layout == "compact":
            self._build_compact(p)
        else:
            self._build_detailed(p)

    def _inset_panel(self, shell, p, pad_x, pad_y):
        if p.get("glass"):
            rim = self._tk.Canvas(shell, highlightthickness=0, bd=0, width=1, height=1, bg=p["bg"])
            rim.place(x=0, y=0, relwidth=1, relheight=1)
            self._bind_drag_and_menu(rim)
            radius = self._px(self._corner_radius)

            def resize(event):
                size = event.width, event.height
                if min(size) < 6:
                    return
                rim.photo = self._cached_photo(
                    ("rim", p["name"], size, radius),
                    lambda: _glass_surface(Image.new("RGBA", size, p["bg"]), radius, p["bg"], border_alpha=24),
                )
                rim.delete("all")
                rim.create_image(0, 0, anchor="nw", image=rim.photo)

            rim.bind("<Configure>", resize)
        panel = self._tk.Frame(shell, bg=p["bg"])
        panel.pack(fill="both", expand=True, padx=pad_x, pady=pad_y)
        self._bind_drag_and_menu(panel)
        return panel

    def _build_minimal(self, p):
        tk = self._tk
        pad_x = self._px(12)
        pad_y = self._px(8)
        ring_size = self._px(36)
        gap = self._px(10)

        num_font = tkfont.Font(root=self._root, family=self._display_family, size=-self._px(18), weight="bold")
        sub_h = self._fonts["minimal_sub"].metrics("linespace")
        readout_h = num_font.metrics("linespace") + self._px(1)
        min_text_w = max(self._px(88), num_font.measure("23h 59m") + self._px(6),
                         self._fonts["minimal_sub"].measure("Unavailable") + self._px(14))
        width = max(self._px(160), pad_x * 2 + ring_size + gap + min_text_w)
        height = max(self._px(56), max(ring_size, readout_h + sub_h) + pad_y * 2)

        shell = tk.Frame(self._container, bg=p["bg"], width=width, height=height)
        shell.pack_propagate(False)
        shell.pack(fill="both", expand=True)
        self._bind_drag_and_menu(shell)
        shell.bind("<Double-Button-1>", lambda e: self._open_dashboard())

        wrap = self._inset_panel(shell, p, pad_x, pad_y)
        wrap.bind("<Double-Button-1>", lambda e: self._open_dashboard())

        self._ring_size = ring_size
        self._small_ring = tk.Canvas(wrap, width=ring_size, height=ring_size,
                                     highlightthickness=0, bd=0, bg=p["bg"])
        self._small_ring.pack(side="left", anchor="center")
        self._bind_drag_and_menu(self._small_ring)
        self._small_ring.bind("<Double-Button-1>", lambda e: self._open_dashboard())

        mid = tk.Frame(wrap, bg=p["bg"])
        mid.pack(side="left", fill="x", expand=True, padx=(gap, 0), anchor="center")
        self._bind_drag_and_menu(mid)
        mid.bind("<Double-Button-1>", lambda e: self._open_dashboard())

        avail_w = max(48, width - pad_x * 2 - ring_size - gap)
        self._compact_text_w = avail_w
        self._compact_base_px = self._px(18)

        self._compact_readout = tk.Canvas(mid, width=avail_w, height=readout_h,
                                          bg=p["bg"], highlightthickness=0, bd=0)
        self._compact_readout.pack(fill="x", anchor="w")
        self._bind_drag_and_menu(self._compact_readout)
        self._compact_readout.bind("<Double-Button-1>", lambda e: self._open_dashboard())

        self._status_row = tk.Frame(mid, bg=p["bg"])
        self._status_row.pack(fill="x", anchor="w")
        self._status_icon_sz = self._px(8)
        self._status_icon = tk.Canvas(self._status_row, width=self._status_icon_sz, height=self._status_icon_sz,
                                      bg=p["bg"], highlightthickness=0, bd=0)
        self._status_icon.pack(side="left", padx=(0, self._px(5)), anchor="center")
        self._status_text = tk.Label(self._status_row, text="Starting", bg=p["bg"],
                                     fg=p["muted"], font=self._fonts["minimal_sub"],
                                     anchor="w", padx=0, pady=0, bd=0)
        self._status_text.pack(side="left", anchor="center")
        self._status_width = max(24, avail_w - self._status_icon_sz - self._px(5))
        for w in (self._status_row, self._status_icon, self._status_text):
            self._bind_drag_and_menu(w)
            w.bind("<Double-Button-1>", lambda e: self._open_dashboard())

    def _build_compact(self, p):
        tk = self._tk
        pad_x = self._px(14)
        pad_y = self._px(12)
        ring_size = self._px(44)
        mid_gap = self._px(12)
        rail_gap = self._px(6)
        btn_sz = self._px(26)
        btn_gap = self._px(2)

        num_font = tkfont.Font(root=self._root, family=self._display_family, size=-self._px(23), weight="bold")
        sub_h = max(self._px(15), self._fonts["compact_sub"].metrics("linespace"))
        readout_h = num_font.metrics("linespace") + self._px(1)
        text_block_h = readout_h + sub_h + self._px(1)
        inner_h = max(ring_size, text_block_h, btn_sz)
        height = max(self._px(72), inner_h + pad_y * 2)

        rail_w = btn_sz * 2 + btn_gap
        min_text_w = max(self._px(122), num_font.measure("23h 59m") + self._px(10))
        width = max(self._px(280), pad_x * 2 + ring_size + mid_gap + min_text_w + rail_gap + rail_w)

        shell = tk.Frame(self._container, bg=p["bg"], width=width, height=height)
        shell.pack_propagate(False)
        shell.pack(fill="both", expand=True)
        self._bind_drag_and_menu(shell)
        shell.bind("<Double-Button-1>", lambda e: self._open_dashboard())

        wrap = self._inset_panel(shell, p, pad_x, pad_y)
        wrap.bind("<Double-Button-1>", lambda e: self._open_dashboard())

        # Fixed trailing area packed first so ring, total, and app name never shift on hover/focus.
        btns = tk.Frame(wrap, bg=p["bg"], width=rail_w, height=btn_sz)
        btns.pack_propagate(False)
        btns.pack(side="right", anchor="center", padx=(rail_gap, 0))
        self._pause_btn_canvas = self._make_icon_btn(
            btns, "pause", self._toggle_pause, p, btn_sz,
            contextual=True, sticky_when=lambda: self._is_paused_state,
        )
        self._pause_btn_canvas.pack(side="left", padx=(0, btn_gap))
        self._dash_btn_canvas = self._make_icon_btn(
            btns, "open", self._open_dashboard, p, btn_sz, contextual=True
        )
        self._dash_btn_canvas.pack(side="left")

        self._ring_size = ring_size
        self._small_ring = tk.Canvas(wrap, width=ring_size, height=ring_size,
                                     highlightthickness=0, bd=0, bg=p["bg"])
        self._small_ring.pack(side="left", anchor="center")
        self._bind_drag_and_menu(self._small_ring)
        self._small_ring.bind("<Double-Button-1>", lambda e: self._open_dashboard())

        mid = tk.Frame(wrap, bg=p["bg"])
        mid.pack(side="left", fill="x", expand=True, padx=(mid_gap, 0), anchor="center")
        self._bind_drag_and_menu(mid)
        mid.bind("<Double-Button-1>", lambda e: self._open_dashboard())

        avail_w = max(60, width - pad_x * 2 - ring_size - mid_gap - rail_gap - rail_w)
        self._compact_text_w = avail_w
        self._compact_base_px = self._px(23)

        self._compact_readout = tk.Canvas(mid, width=avail_w, height=readout_h,
                                          bg=p["bg"], highlightthickness=0, bd=0)
        self._compact_readout.pack(fill="x", anchor="w")
        self._bind_drag_and_menu(self._compact_readout)
        self._compact_readout.bind("<Double-Button-1>", lambda e: self._open_dashboard())

        self._status_row = tk.Frame(mid, bg=p["bg"])
        self._status_row.pack(fill="x", anchor="w", pady=(self._px(1), 0))
        self._status_icon_sz = self._px(14)
        self._status_icon = tk.Canvas(self._status_row, width=self._status_icon_sz, height=self._status_icon_sz,
                                      bg=p["bg"], highlightthickness=0, bd=0)
        self._status_icon.pack(side="left", padx=(0, self._px(6)))
        self._status_text = tk.Label(self._status_row, text="Starting", bg=p["bg"],
                                     fg=p["muted"], font=self._fonts["compact_sub"],
                                     anchor="w", padx=0, pady=0, bd=0)
        self._status_text.pack(side="left")
        self._status_width = max(24, avail_w - self._status_icon_sz - self._px(6))
        for w in (self._status_row, self._status_icon, self._status_text):
            self._bind_drag_and_menu(w)
            w.bind("<Double-Button-1>", lambda e: self._open_dashboard())

    def _build_detailed(self, p):
        tk = self._tk
        pad_x = self._px(16)
        pad_y = self._px(14)
        base_width = self._px(252)
        min_btn_sum = (self._fonts["btn"].measure("Dashboard") + self._px(28)
                       + self._fonts["btn"].measure("Resume") + self._px(28) + self._px(8))
        width = max(base_width, min_btn_sum + pad_x * 2)
        inner_w = width - pad_x * 2

        shell = tk.Frame(self._container, bg=p["bg"], width=width)
        shell.pack(fill="both", expand=True)
        self._bind_drag_and_menu(shell)

        outer = self._inset_panel(shell, p, pad_x, pad_y)

        # Quiet header: status dot + word on left, compact borderless utility icons on right.
        hdr = tk.Frame(outer, bg=p["bg"])
        hdr.pack(fill="x", pady=(0, self._px(10)))
        self._bind_drag_and_menu(hdr)

        win_btns = tk.Frame(hdr, bg=p["bg"])
        win_btns.pack(side="right", anchor="center")
        hbtn_sz = self._px(24)
        self._make_icon_btn(win_btns, "collapse", self._toggle_compact, p, hbtn_sz).pack(side="left", padx=(0, self._px(2)))
        self._make_icon_btn(win_btns, "close", lambda: self.set_visible(False), p, hbtn_sz).pack(side="left")

        status_wrap = tk.Frame(hdr, bg=p["bg"])
        status_wrap.pack(side="left", anchor="center")
        self._header_dot = tk.Canvas(status_wrap, width=self._px(8), height=self._px(8),
                                     bg=p["bg"], highlightthickness=0, bd=0)
        self._header_dot.pack(side="left", padx=(0, self._px(6)))
        self._header_status_lbl = tk.Label(status_wrap, text="", bg=p["bg"], fg=p["muted"],
                                           font=self._fonts["status_hdr"], padx=0, pady=0, bd=0)
        self._header_status_lbl.pack(side="left")
        for w in (status_wrap, self._header_dot, self._header_status_lbl):
            self._bind_drag_and_menu(w)
        self._root.update_idletasks()
        self._header_status_w = max(24, inner_w - win_btns.winfo_reqwidth() - self._px(20))

        # Horizontal hero: clean 56px screen-time ring + prominent total + current app line.
        hero_pad_x = self._px(12)
        hero_pad_y = self._px(12)
        self._wheel_size = self._px(56)
        big_h = tkfont.Font(root=self._root, family=self._display_family,
                            size=-self._px(26), weight="bold").metrics("linespace")
        sub_h = max(self._px(15), self._fonts["compact_sub"].metrics("linespace"))
        hero_h = max(self._wheel_size + hero_pad_y * 2, big_h + sub_h + self._px(4) + hero_pad_y * 2)
        self._hero_w = inner_w
        self._hero_h = hero_h
        self._hero_pad_x = hero_pad_x
        self._hero_pad_y = hero_pad_y
        self._hero_radius = self._px(14)
        self._hero_text_w = max(60, inner_w - hero_pad_x * 2 - self._wheel_size - self._px(12))

        self._hero_canvas = tk.Canvas(outer, width=inner_w, height=hero_h,
                                      bg=p["bg"], highlightthickness=0, bd=0, cursor="hand2")
        self._hero_canvas.pack(fill="x", pady=(0, self._px(12)))
        self._bind_drag_and_menu(self._hero_canvas)
        self._hero_canvas.bind("<Double-Button-1>", lambda e: self._open_dashboard())

        # Section header
        sec = tk.Frame(outer, bg=p["bg"])
        sec.pack(fill="x", pady=(0, self._px(6)))
        self._bind_drag_and_menu(sec)
        sec_lbl = tk.Label(sec, text="Top apps", bg=p["bg"], fg=p["muted"],
                           font=self._fonts["section"], padx=0, pady=0, bd=0)
        sec_lbl.pack(side="left")
        self._count_lbl = tk.Label(sec, text="", bg=p["bg"], fg=p["muted"],
                                   font=self._fonts["count"], padx=0, pady=0, bd=0)
        self._count_lbl.pack(side="right")
        for w in (sec_lbl, self._count_lbl):
            self._bind_drag_and_menu(w)

        # Steady 3-slot Top apps list
        badge_sz = self._px(24)
        bar_h = max(3, self._px(3.5))
        row_pad_y = self._px(4)
        row_gap_x = self._px(9)
        self._badge_sz = badge_sz
        self._badge_radius = self._px(7)
        self._bar_h = bar_h
        self._row_text_w = max(60, inner_w - badge_sz - row_gap_x)

        rows_holder = tk.Frame(outer, bg=p["bg"])
        self._bind_drag_and_menu(rows_holder)
        self._rows_holder = rows_holder
        self._app_rows = []
        self._row_bars = []

        name_h = self._fonts["app_name"].metrics("linespace")
        time_h = self._fonts["app_time"].metrics("linespace")
        row_content_h = max(badge_sz, max(name_h, time_h) + self._px(4) + bar_h)
        row_total_h = row_content_h + row_pad_y * 2
        slots_h = row_total_h * 3
        rows_holder.configure(height=slots_h)
        rows_holder.pack_propagate(False)

        for _ in range(3):
            rf = tk.Frame(rows_holder, bg=p["bg"], pady=row_pad_y)
            rf.pack(fill="x")
            swatch = tk.Canvas(rf, width=badge_sz, height=badge_sz,
                               bg=p["bg"], highlightthickness=0, bd=0)
            swatch.pack(side="left", anchor="center")

            body = tk.Frame(rf, bg=p["bg"])
            body.pack(side="left", fill="x", expand=True, padx=(row_gap_x, 0), anchor="center")

            top_line = tk.Frame(body, bg=p["bg"])
            top_line.pack(fill="x")
            time_lbl = tk.Label(top_line, text="", bg=p["bg"], fg=p["ink"],
                                font=self._fonts["app_time"], anchor="e", padx=0, pady=0, bd=0)
            time_lbl.pack(side="right")
            name_lbl = tk.Label(top_line, text="", bg=p["bg"], fg=p["ink"],
                                font=self._fonts["app_name"], anchor="w", padx=0, pady=0, bd=0)
            name_lbl.pack(side="left", fill="x", expand=True, padx=(0, self._px(6)))

            bar_canvas = tk.Canvas(body, width=self._row_text_w, height=bar_h,
                                   bg=p["bg"], highlightthickness=0, bd=0)
            bar_canvas.pack(fill="x", pady=(self._px(4), 0))

            for w in (rf, swatch, body, top_line, name_lbl, time_lbl, bar_canvas):
                self._bind_drag_and_menu(w)
            self._app_rows.append((rf, swatch, name_lbl, time_lbl))
            self._row_bars.append(bar_canvas)

        empty_box = tk.Frame(rows_holder, bg=p["bg"])
        empty_icon_sz = self._px(28)
        empty_ic = tk.Canvas(empty_box, width=empty_icon_sz, height=empty_icon_sz,
                             bg=p["bg"], highlightthickness=0, bd=0)
        empty_ic.pack(pady=(0, self._px(5)))
        ei_bg = _mix(p["accent_tint"], p["bg"], 0.14)
        ei_bg_photo = self._cached_photo(
            ("empty_bg", p["name"], empty_icon_sz),
            lambda: render_app_badge_bg(empty_icon_sz, round(empty_icon_sz * 0.30), ei_bg, p["bg"]),
        )
        ei_fg_photo = self._cached_photo(
            ("empty_fg", p["name"], self._px(14)),
            lambda: render_vector_icon(self._px(14), "monitor", p["accent_tint"], bg_hex=ei_bg, stroke_scale=1.15),
        )
        empty_ic.create_image(empty_icon_sz / 2, empty_icon_sz / 2, image=ei_bg_photo)
        empty_ic.create_image(empty_icon_sz / 2, empty_icon_sz / 2, image=ei_fg_photo)
        et = tk.Label(empty_box, text="No activity yet", bg=p["bg"], fg=p["ink"],
                      font=self._fonts["empty_title"], padx=0, pady=0, bd=0)
        et.pack()
        es = tk.Label(empty_box, text="Apps appear as you work", bg=p["bg"], fg=p["muted"],
                      font=self._fonts["empty_sub"], padx=0, pady=0, bd=0)
        es.pack(pady=(self._px(1), 0))
        for w in (empty_box, empty_ic, et, es):
            self._bind_drag_and_menu(w)
        self._empty_box = empty_box

        rows_holder.pack(fill="x", pady=(0, self._px(12)))

        # Bottom actions (quiet, compact height)
        btn_h = max(self._px(32), self._fonts["btn"].metrics("linespace") + self._px(12))
        btn_gap = self._px(8)
        btn_r = self._px(9)
        bar = tk.Frame(outer, bg=p["bg"])
        bar.pack(fill="x")
        pause_w = max(self._px(82), self._fonts["btn"].measure("Resume") + self._px(32))
        dash_w = max(self._px(100), inner_w - pause_w - btn_gap)
        if dash_w + pause_w + btn_gap > inner_w:
            pause_w = max(self._px(76), (inner_w - btn_gap) * 42 // 100)
            dash_w = inner_w - btn_gap - pause_w

        self._dash_btn_label = self._make_pill_button(
            bar, dash_w, btn_h, btn_r, "arrow", "Dashboard",
            self._open_dashboard, p, primary=True,
        )
        self._dash_btn_label.pack(side="left")
        self._pause_btn_label = self._make_pill_button(
            bar, pause_w, btn_h, btn_r, "pause", "Pause",
            self._toggle_pause, p, primary=False,
        )
        self._pause_btn_label.pack(side="right")

        self._root.update_idletasks()
        shell.configure(height=max(self._px(292), outer.winfo_reqheight() + pad_y * 2))
        shell.pack_propagate(False)

    def _status_info(self, data):
        """Return (dot_color, short_status, app_or_state_label, active_app_name, active_app_icon)."""
        p = self._palette
        paused = bool(data.get("paused"))
        raw = data.get("status", "starting")
        cur_app = _clean_text(data.get("current_app") or "")
        if cur_app.casefold() in _PRIVATE_LABELS:
            cur_app = ""
        if paused:
            return p["paused"], "Paused", "Paused", "", None
        if raw == "active":
            icon = None
            if cur_app:
                icon = data.get("current_app_icon") or next(
                    (a.get("icon") for a in (data.get("apps") or []) if a.get("name") == cur_app and a.get("icon")),
                    None,
                )
                if not icon:
                    icon = logos.fallback("app", cur_app)
            return p["ok"], "Tracking", (cur_app or "Tracking"), cur_app, icon
        if raw == "idle":
            return p["idle"], "Away", "Away", "", None
        if raw == "excluded":
            return p["paused"], "Excluded", "Excluded", "", None
        if raw == "locked":
            return p["paused"], "Locked", "Locked", "", None
        if raw == "error":
            return p["error"], "Unavailable", "Unavailable", "", None
        if raw == "offline":
            return p["paused"], "Offline", "Offline", "", None
        apps = data.get("apps") or []
        return p["muted"], "Starting", ("Ready" if apps else "No activity yet"), "", None

    def _draw_mixed_duration(self, canvas, x, y, seconds, color, max_w, base_px, anchor="w"):
        """Draw duration with bold larger numerals and baseline-aligned unit letters."""
        parts = _duration_parts(seconds)
        size = int(round(base_px))
        min_size = max(13, self._px(14))
        while size >= min_size:
            num_font = tkfont.Font(root=self._root, family=self._display_family, size=-size, weight="bold")
            unit_font = tkfont.Font(root=self._root, family=self._display_family,
                                    size=-max(9, round(size * 0.56)), weight="bold")
            space = max(3, round(size * 0.20))
            unit_gap = max(1, round(size * 0.05))
            total_w = 0
            for idx, (num, unit) in enumerate(parts):
                if idx:
                    total_w += space
                total_w += num_font.measure(num) + unit_gap + unit_font.measure(unit)
            if total_w <= max_w or size == min_size:
                break
            size -= 2

        num_asc = num_font.metrics("ascent")
        num_desc = num_font.metrics("descent")
        if anchor == "w":
            baseline_y = y + (num_asc - num_desc * 0.45) / 2
        else:
            baseline_y = y + num_asc - num_desc * 0.15
        cur_x = x
        for idx, (num, unit) in enumerate(parts):
            if idx:
                cur_x += space
            canvas.create_text(cur_x, baseline_y, text=num, fill=color, font=num_font, anchor="sw")
            cur_x += num_font.measure(num) + unit_gap
            unit_y = baseline_y - num_desc + unit_font.metrics("descent")
            canvas.create_text(cur_x, unit_y, text=unit, fill=color, font=unit_font, anchor="sw")
            cur_x += unit_font.measure(unit)
        return num_font.metrics("linespace")

    def _paint_wheel(self, canvas, data, size, x, y, thickness=None, track_override=None):
        apps = (data.get("apps") or [])[:6]
        stroke = thickness if thickness is not None else max(3, round(size * 0.125))
        pal = self._palette if track_override is None else {**self._palette, "track": track_override}
        ring = render_donut(size, stroke, data.get("total", 0), apps, pal, bool(data.get("paused")))
        photo = ImageTk.PhotoImage(ring, master=self._root)
        canvas.wheel = photo
        canvas.create_image(x, y, image=photo, tags="wheel")

    def _make_current_app_icon(self, size, name, icon_uri, bg_hex):
        p = self._palette
        if icon_uri:
            key = ("cur_logo", p["name"], size, bg_hex, icon_uri)
            def build():
                decoded = _decode_logo(icon_uri, size)
                if decoded is None:
                    raise ValueError("Invalid icon")
                canvas = Image.new("RGBA", (size, size), _hex_rgb(bg_hex) + (255,))
                canvas.alpha_composite(decoded, ((size - decoded.width) // 2, (size - decoded.height) // 2))
                return canvas
            try:
                return self._cached_photo(key, build)
            except (ValueError, OSError):
                pass
        initial = (name[:1].upper() if name else "?")
        tint = p["series"][0]
        chip_bg = _mix(tint, bg_hex, 0.22)
        chip_fg = _mix(tint, p["ink"], 0.65)
        key = ("cur_mono", p["name"], size, bg_hex, initial)
        def make_mono():
            return render_app_badge_bg(size, max(3, round(size * 0.28)), chip_bg, bg_hex)
        return self._cached_photo(key, make_mono), initial, chip_fg

    def _paint_status_indicator(self, canvas, size, dot_color, active_app, active_icon, bg_hex, draw_app=True):
        canvas.delete("all")
        if draw_app and active_app:
            result = self._make_current_app_icon(size, active_app, active_icon, bg_hex)
            if isinstance(result, tuple):
                bg_photo, initial, fg = result
                canvas.create_image(size / 2, size / 2, image=bg_photo)
                canvas.create_text(size / 2, size / 2, text=initial, fill=fg, font=self._fonts["badge_sm"])
            else:
                canvas.create_image(size / 2, size / 2, image=result)
            return
        dot_sz = max(6, min(size, self._px(8)))
        key = ("status_dot", self._palette["name"], dot_sz, dot_color, bg_hex)
        dot_photo = self._cached_photo(
            key, lambda: render_vector_icon(dot_sz, "dot", dot_color, bg_hex=bg_hex)
        )
        canvas.create_image(size / 2, size / 2, image=dot_photo)

    def _paint_hero(self, data, sub_label, dot_color, active_app, active_icon, paused):
        p = self._palette
        c = self._hero_canvas
        c.delete("all")
        hero_key = ("hero_card", p["name"], self._hero_w, self._hero_h, self._hero_radius, paused)
        bg_photo = self._cached_photo(
            hero_key,
            lambda: render_hero_card(self._hero_w, self._hero_h, self._hero_radius, p, paused=paused),
        )
        c.create_image(0, 0, image=bg_photo, anchor="nw")

        ws = self._wheel_size
        ring_cx = self._hero_pad_x + ws / 2
        ring_cy = self._hero_h / 2
        hero_fill = p["hero_paused_stops"][1] if paused else p["hero_stops"][1]
        hero_track = _mix(p["hero_muted"], hero_fill, 0.24)
        self._paint_wheel(c, data, ws, ring_cx, ring_cy, thickness=max(4, round(ws * 0.125)), track_override=hero_track)

        tx = self._hero_pad_x + ws + self._px(12)
        sub_font = self._fonts["compact_sub"]
        sub_h = sub_font.metrics("linespace")
        num_px = self._px(26)
        num_font_probe = tkfont.Font(root=self._root, family=self._display_family, size=-num_px, weight="bold")
        num_h = num_font_probe.metrics("linespace")
        block_h = num_h + self._px(1) + sub_h
        top_y = (self._hero_h - block_h) / 2

        self._draw_mixed_duration(
            c, tx, top_y, float(data.get("total", 0)),
            p["hero_ink"], self._hero_text_w, num_px, anchor="nw",
        )

        # App icon or status dot + truncated label under the total
        sub_y = top_y + num_h + self._px(1) + sub_h / 2
        ic_sz = self._px(13)
        if active_app:
            result = self._make_current_app_icon(ic_sz, active_app, active_icon, hero_fill)
            if isinstance(result, tuple):
                bg_p, initial, fg = result
                c.create_image(tx + ic_sz / 2, sub_y, image=bg_p)
                c.create_text(tx + ic_sz / 2, sub_y, text=initial, fill=fg, font=self._fonts["badge_sm"])
            else:
                c.create_image(tx + ic_sz / 2, sub_y, image=result)
            label_x = tx + ic_sz + self._px(5)
            label_max = self._hero_text_w - ic_sz - self._px(5)
        else:
            dot_sz = self._px(7)
            dot_photo = self._cached_photo(
                ("hero_dot", p["name"], dot_sz, dot_color, hero_fill),
                lambda: render_vector_icon(dot_sz, "dot", dot_color, bg_hex=hero_fill),
            )
            c.create_image(tx + dot_sz / 2, sub_y, image=dot_photo)
            label_x = tx + dot_sz + self._px(5)
            label_max = self._hero_text_w - dot_sz - self._px(5)

        sub_txt = _fit_text(sub_label, sub_font, label_max)
        c.create_text(label_x, sub_y, text=sub_txt, fill=p["hero_muted"], font=sub_font, anchor="w")

    def _paint(self, data, force=False):
        expected = _resolve_palette(self.cfg.get("widget_theme", "system"))
        if expected["name"] != self._palette["name"]:
            self._build_ui()
            self._place_window()
            self._apply_win32_chrome()
            force = True

        p = self._palette
        layout = self._layout()
        total = float(data.get("total", 0))
        apps = list(data.get("apps") or [])
        paused = bool(data.get("paused"))
        self._is_paused_state = paused
        dot_color, pill_text, sub_label, active_app, active_icon = self._status_info(data)

        top_sig = tuple((str(a.get("name", "")), int(round(a.get("seconds", 0) / 5)), a.get("icon")) for a in apps[:6])
        paint_key = (p["name"], layout, fmt_duration(total), pill_text, sub_label, active_app,
                     bool(active_icon), paused, len(apps), top_sig)
        if not force and paint_key == self._paint_key:
            return
        self._paint_key = paint_key

        if layout in ("minimal", "compact"):
            rs = self._ring_size
            self._small_ring.delete("all")
            self._paint_wheel(self._small_ring, data, rs, rs / 2, rs / 2,
                              thickness=max(3, round(rs * (0.14 if layout == "minimal" else 0.125))))

            rc = self._compact_readout
            rc.delete("all")
            rh = int(rc["height"])
            self._draw_mixed_duration(rc, 0, rh / 2, total, p["ink"],
                                      self._compact_text_w, self._compact_base_px, anchor="w")

            if layout == "minimal":
                self._paint_status_indicator(self._status_icon, self._status_icon_sz,
                                             dot_color, "", None, p["bg"], draw_app=False)
                _fit_label(self._status_text, pill_text, self._status_width)
            else:
                self._paint_status_indicator(self._status_icon, self._status_icon_sz,
                                             dot_color, active_app, active_icon, p["bg"], draw_app=True)
                _fit_label(self._status_text, sub_label, self._status_width)
                if self._pause_btn_canvas is not None:
                    self._pause_btn_canvas._icon_kind = "play" if paused else "pause"
                self._sync_contextual_controls()
            return

        # ── Detailed layout ──
        self._header_dot.delete("all")
        hd_sz = self._px(7)
        hd_photo = self._cached_photo(
            ("hdr_dot", p["name"], hd_sz, dot_color, p["bg"]),
            lambda: render_vector_icon(hd_sz, "dot", dot_color, bg_hex=p["bg"]),
        )
        self._header_dot.create_image(self._px(4), self._px(4), image=hd_photo)
        self._header_status_lbl.configure(fg=p["muted"])
        _fit_label(self._header_status_lbl, pill_text, self._header_status_w)

        self._paint_hero(data, sub_label, dot_color, active_app, active_icon, paused)
        self._count_lbl.configure(text=str(len(apps)) if apps else "")

        self._dynamic_photos.clear()
        if not apps:
            for rf, *_ in self._app_rows:
                rf.pack_forget()
            self._empty_box.place(relx=0.5, rely=0.5, anchor="center")
        else:
            self._empty_box.place_forget()
            max_sec = max(1.0, total)
            bsz = self._badge_sz
            br = self._badge_radius
            for idx, (rf, swatch, name_lbl, time_lbl) in enumerate(self._app_rows):
                bar_canvas = self._row_bars[idx]
                if idx < len(apps):
                    app = apps[idx]
                    raw_name = _clean_text(app.get("name", "")) or "App"
                    sec = float(app.get("seconds", 0))
                    color = p["other"] if paused else p["series"][idx % len(p["series"])]

                    badge_bg = _mix(color, p["bg"], 0.14)
                    badge_fg = _mix(color, p["ink"], 0.68)
                    b_photo = self._cached_photo(
                        ("app_badge", p["name"], bsz, br, badge_bg),
                        lambda bbg=badge_bg: render_app_badge_bg(bsz, br, bbg, p["bg"]),
                    )
                    initial = raw_name[:1].upper() if raw_name else "?"
                    swatch.delete("all")
                    swatch.create_image(bsz / 2, bsz / 2, image=b_photo)
                    logo_uri = app.get("icon", "")
                    photo = None
                    if isinstance(logo_uri, str) and logo_uri.startswith("data:image/png;base64,"):
                        def make_logo(uri=logo_uri):
                            decoded = _decode_logo(uri, self._px(16))
                            if decoded is None:
                                raise ValueError("Invalid icon")
                            return decoded
                        try:
                            photo = self._cached_photo(("logo", bsz, logo_uri), make_logo)
                        except (ValueError, OSError):
                            pass
                    swatch.logo = photo
                    if photo:
                        swatch.create_image(bsz / 2, bsz / 2, image=photo)
                    else:
                        swatch.create_text(bsz / 2, bsz / 2, text=initial, fill=badge_fg, font=self._fonts["badge"])

                    time_lbl.configure(text=fmt_duration(sec))
                    time_w = time_lbl.winfo_reqwidth()
                    _fit_label(name_lbl, raw_name, self._row_text_w - time_w - self._px(6))

                    ratio = max(0.0, min(1.0, sec / max_sec))
                    bar_img = render_progress_bar(self._row_text_w, self._bar_h, ratio, p["track"], color, p["bg"])
                    bar_photo = ImageTk.PhotoImage(bar_img, master=self._root)
                    self._dynamic_photos[f"bar_{idx}"] = bar_photo
                    bar_canvas.delete("all")
                    bar_canvas.create_image(0, 0, image=bar_photo, anchor="nw")
                    rf.pack(fill="x")
                else:
                    rf.pack_forget()

        if self._pause_btn_label is not None:
            self._pause_btn_label._btn_text = "Resume" if paused else "Pause"
            self._pause_btn_label._btn_kind = "play" if paused else "pause"
            self._pause_btn_label._draw_state(self._pause_btn_label._btn_state)

    def _refresh(self):
        if self._stop_flag or self._root is None:
            return
        if self._visible:
            try:
                data = self.fetch_summary()
            except Exception:
                data = {"total": 0, "apps": [], "paused": False, "status": "offline"}
            self._last_data = data
            self._paint(data)
        self._refresh_timer = self._root.after(self.REFRESH_MS, self._refresh)

    def _poll_commands(self):
        if self._root is None:
            return
        try:
            while True:
                cmd, arg = self._cmds.get_nowait()
                if cmd == "visible":
                    if arg:
                        self._root.deiconify()
                        self._apply_win32_chrome()
                        try:
                            self._last_data = self.fetch_summary()
                            self._paint(self._last_data, force=True)
                        except Exception:
                            pass
                    else:
                        self._root.withdraw()
                elif cmd == "refresh":
                    if self._visible:
                        try:
                            self._last_data = self.fetch_summary()
                            self._paint(self._last_data)
                        except Exception:
                            pass
                elif cmd == "theme":
                    self._refresh_theme()
                elif cmd == "stop":
                    if self._refresh_timer is not None:
                        self._root.after_cancel(self._refresh_timer)
                        self._refresh_timer = None
                    try:
                        self._root.quit()
                    finally:
                        self._root.destroy()
                    return
        except queue.Empty:
            pass
        self._root.after(120, self._poll_commands)


def _http_fetch(port):
    url = f"http://127.0.0.1:{port}/api/summary?range=today"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(url, timeout=2) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _http_set_paused(port, paused):
    base = f"http://127.0.0.1:{port}"
    req = urllib.request.Request(
        base + "/api/pause",
        data=json.dumps({"paused": bool(paused)}).encode("utf-8"),
        headers={"Content-Type": "application/json", "Origin": base, "X-Wellbeing": "1"},
        method="POST",
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=2):
        pass


def main():
    """Standalone desktop widget mode: python -m wellbeing.widget"""
    cfg = config.load()
    port = cfg["port"]
    url = f"http://127.0.0.1:{port}/"
    widget = DesktopWidget(
        cfg=cfg,
        fetch_summary=lambda: _http_fetch(port),
        set_paused=lambda p: _http_set_paused(port, p),
        url=url,
    )
    widget._visible = True
    widget.run()


if __name__ == "__main__":
    main()
