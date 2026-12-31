"""Floating, 100% local Windows desktop widget for Digital Wellbeing (v1.7.0)."""
import base64
from io import BytesIO
import ctypes
import json
import math
import queue
import sys
import tkinter.font as tkfont
import urllib.request
import webbrowser

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageTk

from . import config, widget_themes

LIGHT = {
    "name": "light",
    "bg": "#ffffff",
    "page": "#f6f6fb",
    "surface": "#ffffff",
    "surface_hover": "#f3f2fa",
    "surface_press": "#e7e3f7",
    "border": "#e6e6ef",
    "ink": "#1c1c32",
    "muted": "#656579",
    "track": "#eeedf5",
    "soft": "#f3f2fa",
    "btn_bg": "#f3f2fa",
    "btn_hover": "#e7e3f7",
    "btn_press": "#dbd4f3",
    "btn_border": "#e2dff0",
    "accent": "#6544cc",
    "accent_hover": "#5536ba",
    "accent_press": "#462b9d",
    "accent_tint": "#6544cc",
    "accent_text": "#ffffff",
    "hero_ink": "#221a43",
    "hero_muted": "#4b3d77",
    "hero_stops": ("#e0d9ff", "#cabcff", "#a889ff"),
    "hero_paused_stops": ("#e6e4f2", "#d8d5e8", "#c5c0da"),
    "ok": "#087a62",
    "idle": "#b57413",
    "paused": "#656579",
    "error": "#b33a47",
    "series": ["#8365ee", "#229e93", "#f38555", "#e66daf", "#508bfa", "#d5a332"],
    "other": "#9495a8",
}

DARK = {
    "name": "dark",
    "bg": "#1c1c26",
    "page": "#101016",
    "surface": "#1c1c26",
    "surface_hover": "#282835",
    "surface_press": "#333346",
    "border": "#30303e",
    "ink": "#f6f5ff",
    "muted": "#aeacbf",
    "track": "#30303d",
    "soft": "#282835",
    "btn_bg": "#282835",
    "btn_hover": "#333346",
    "btn_press": "#3f3f57",
    "btn_border": "#363649",
    "accent": "#6746d1",
    "accent_hover": "#7857e0",
    "accent_press": "#5536ba",
    "accent_tint": "#b8a1ff",
    "accent_text": "#ffffff",
    "hero_ink": "#221a43",
    "hero_muted": "#4b3d77",
    "hero_stops": ("#e0d9ff", "#cabcff", "#a889ff"),
    "hero_paused_stops": ("#dcd9ec", "#ccc8df", "#b7b2cd"),
    "ok": "#66e8bb",
    "idle": "#ebcb65",
    "paused": "#8687a0",
    "error": "#ff9799",
    "series": ["#ac91ff", "#60dfc4", "#ff9b72", "#fb8cbd", "#74adff", "#ebcb65"],
    "other": "#8687a0",
}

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
    return text[: max_chars - 1].rstrip() + "…"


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
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        label.configure(text=text[:mid].rstrip() + "\u2026")
        if label.winfo_reqwidth() <= width:
            lo = mid
        else:
            hi = mid - 1
    label.configure(text=text[:lo].rstrip() + "\u2026")


def _linear_gradient(size, stops, angle_deg=116.0):
    """Render a smooth 3-stop linear gradient RGBA image."""
    w, h = size
    # Render at half-res (or capped) then upsample with BICUBIC for silky smooth speed.
    gw, gh = min(w, 220), min(h, 160)
    rad = math.radians(angle_deg)
    dx, dy = math.cos(rad), math.sin(rad)
    # Project corners onto axis to normalize range to [0, 1].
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
            t = ((x * dx + yd) - pmin) / span
            if t < 0.0:
                t = 0.0
            elif t > 1.0:
                t = 1.0
            if t <= 0.48:
                rgba = _lerp_rgba(c0, c1, t / 0.48)
            else:
                rgba = _lerp_rgba(c1, c2, (t - 0.48) / 0.52)
            pixels[idx:idx + 4] = bytes(rgba)
            idx += 4
    grad = Image.frombytes("RGBA", (gw, gh), bytes(pixels))
    return grad.resize((w, h), Image.Resampling.BICUBIC)


def _rounded_mask(size, radius, ss=4):
    w, h = size
    mask = Image.new("L", (w * ss, h * ss), 0)
    d = ImageDraw.Draw(mask)
    d.rounded_rectangle((0, 0, w * ss - 1, h * ss - 1), radius=round(radius * ss), fill=255)
    return mask.resize((w, h), Image.Resampling.LANCZOS)


def _glass_surface(face, radius, background):
    """Light the curved lip from above and reflect a softer line at the bottom."""
    w, h = face.size
    radius = min(radius, h / 2)
    mask = _rounded_mask(face.size, radius, ss=2)
    inset = Image.new("L", face.size)
    inset.paste(_rounded_mask((w - 2, h - 2), radius - 1, ss=2), (1, 1))
    edge = ImageChops.subtract(mask, inset)
    strength = Image.new("L", (3, 5))
    strength.putdata([210, 132, 84, 106, 42, 30, 44, 24, 35, 32, 36, 88, 68, 122, 196])
    light = ImageChops.multiply(edge, strength.resize(face.size, Image.Resampling.BILINEAR))
    halo = light.filter(ImageFilter.GaussianBlur(min(4, radius / 6)))
    face = face.copy()
    face.paste("white", (0, 0, w, h), ImageChops.add(light, halo))
    out = Image.new("RGBA", face.size, background)
    out.paste(face, (0, 0), mask)
    return out


def render_hero_card(width, height, radius, palette, paused=False):
    bg_rgba = _hex_rgb(palette["bg"]) + (255,)
    stops = palette["hero_paused_stops"] if paused else palette["hero_stops"]
    card = _linear_gradient((width, height), stops, angle_deg=116.0)

    if palette.get("glass"):
        return _glass_surface(card, radius, palette["bg"])
    mask = _rounded_mask((width, height), radius)
    out = Image.new("RGBA", (width, height), bg_rgba)
    out.paste(card, (0, 0), mask)
    return out


def render_pill_button(width, height, radius, bg, fill, border=None, border_w=1):
    """Render a silky supersampled rounded pill button background."""
    ss = 4
    W, H = width * ss, height * ss
    img = Image.new("RGBA", (W, H), _hex_rgb(bg) + (255,))
    draw = ImageDraw.Draw(img)
    inset = ss // 2 if border else 0
    outline = (_hex_rgb(border) + (255,)) if border else None
    bw = max(1, round(border_w * ss)) if border else 0
    draw.rounded_rectangle((inset, inset, W - 1 - inset, H - 1 - inset),
                           radius=round(radius * ss), fill=_hex_rgb(fill) + (255,),
                           outline=outline, width=bw)
    return img.resize((width, height), Image.Resampling.LANCZOS)


def render_progress_bar(width, height, ratio, track_hex, fill_hex, bg_hex):
    """Render a crisp supersampled rounded track + proportional progress pill."""
    ss = 4
    w, h = max(8, int(width)), max(4, int(height))
    W, H = w * ss, h * ss
    img = Image.new("RGBA", (W, H), _hex_rgb(bg_hex) + (255,))
    draw = ImageDraw.Draw(img)
    rad = H // 2
    draw.rounded_rectangle((0, 0, W - 1, H - 1), radius=rad, fill=_hex_rgb(track_hex) + (255,))
    r = max(0.0, min(1.0, float(ratio)))
    if r > 0.0:
        fw = max(H, round(W * r))
        fw = min(W, fw)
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
        r = round((radius if radius is not None else size * 0.34) * ss)
        draw.rounded_rectangle((0, 0, S - 1, S - 1), radius=r, fill=_hex_rgb(hover_hex) + (255,))

    col = _hex_rgb(color_hex) + (255,)
    sw = max(2, round(S * 0.088 * stroke_scale))
    rc = sw / 2.0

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
    elif kind == "grid":
        for bx in (0.12, 0.56):
            for by in (0.12, 0.56):
                round_box(bx, by, bx + 0.32, by + 0.32, r=0.09)
    elif kind == "collapse":
        line(0.28, 0.54, 0.72, 0.54)
    elif kind == "expand":
        round_box(0.24, 0.24, 0.76, 0.76, r=0.12)
        line(0.37, 0.60, 0.63, 0.60)
        line(0.37, 0.40, 0.52, 0.40)
    elif kind == "close":
        line(0.30, 0.30, 0.70, 0.70)
        line(0.70, 0.30, 0.30, 0.70)
    elif kind == "pause":
        pw = max(3, round(S * 0.135))
        line(0.36, 0.27, 0.36, 0.73, width=pw)
        line(0.64, 0.27, 0.64, 0.73, width=pw)
    elif kind == "play":
        pts = [(0.34 * S, 0.25 * S), (0.74 * S, 0.50 * S), (0.34 * S, 0.75 * S)]
        draw.polygon(pts, fill=col)
    elif kind == "open":
        line(0.27, 0.73, 0.73, 0.27)
        line(0.42, 0.27, 0.73, 0.27)
        line(0.73, 0.27, 0.73, 0.58)
    elif kind == "arrow":
        line(0.20, 0.50, 0.80, 0.50)
        line(0.56, 0.26, 0.80, 0.50)
        line(0.56, 0.74, 0.80, 0.50)
    elif kind == "dot":
        draw.ellipse((0.20 * S, 0.20 * S, 0.80 * S, 0.80 * S), fill=col)
    elif kind == "halo_dot":
        halo = _hex_rgb(color_hex) + (46,)
        draw.ellipse((0.06 * S, 0.06 * S, 0.94 * S, 0.94 * S), fill=halo)
        draw.ellipse((0.25 * S, 0.25 * S, 0.75 * S, 0.75 * S), fill=col)
    return img.resize((size, size), Image.Resampling.LANCZOS)


def render_donut(size, thickness, total, apps, palette, paused=False):
    """Render a razor-sharp anti-aliased donut ring (preserved for API/test compatibility)."""
    scale = 4
    S = size * scale
    T = thickness * scale
    pad = max(2 * scale, 4)
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    box = (pad, pad, S - pad, S - pad)

    draw.arc(box, 0, 360, fill=palette["track"], width=T)

    if total and total > 0 and apps:
        parts = list(apps[:6])
        rest = sum(a["seconds"] for a in apps[6:])
        if rest > 0:
            parts.append({"name": "Other", "seconds": rest, "other": True})
        gap = 2.4 if len(parts) > 1 else 0.0
        angle = -90.0
        for idx, part in enumerate(parts):
            sweep = (part["seconds"] / total) * 360.0
            span = max(0.0, sweep - gap)
            if span >= 0.8:
                color = palette["other"] if (paused or part.get("other")) else palette["series"][idx % len(palette["series"])]
                draw.arc(box, angle, angle + span, fill=color, width=T)
            angle += sweep

    return img.resize((size, size), Image.Resampling.LANCZOS)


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
        palette.update(name=pack["id"], bg=surface, page=surface, surface=surface, surface_hover=hover,
                       surface_press=_mix(hover, pack["border"], .6), border=pack["border"], ink=pack["ink"],
                       muted=pack["muted"], track=hover, soft=hover, btn_bg=hover, btn_hover=_mix(hover, surface, .72),
                       btn_press=_mix(hover, pack["border"], .6), btn_border=pack["border"], accent=accent,
                       accent_hover=_mix(accent, "#ffffff" if dark else "#000000", .88),
                       accent_press=_mix(accent, "#ffffff" if dark else "#000000", .76), accent_tint=accent,
                       accent_text=text, hero_ink=pack["ink"], hero_muted=pack["muted"], hero_stops=tuple(pack["hero"]),
                       hero_paused_stops=(surface, hover, surface), glass=pack["glass"], ok=pack["muted"],
                       series=[accent, *palette["series"][1:]])
        if pack["glass"]:
            palette.update(accent_tint="#93d8ff", series=["#49aeff", "#62efce", "#ffb390"],
                           track="#243140", btn_hover="#405c79", btn_press="#142840")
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
    """Floating desktop widget styled to match the v1.4.0 Digital Wellbeing dashboard."""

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
        self._pause_btn_label = None
        self._dash_btn_label = None
        self._win11_rounded = False
        self._glass_clip = False
        self._acrylic = False
        self._hovered = False
        self._hover_check_pending = False
        self._transparency = True
        self._photos = {}  # bounded cache for static PhotoImage assets
        self._dynamic_photos = {}  # current dynamic row/bar PhotoImages kept alive for Tk
        self._fonts = {}
        self._body_family = "Segoe UI"
        self._display_family = "Segoe UI"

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
        root.title("Digital Wellbeing Widget")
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
        winapi.enable_rounded_corners(hwnd, native=not glass)
        if glass or self._glass_clip:
            self._glass_clip = winapi.clip_widget_corners(hwnd, 2 * self._px(30) if glass else 0) and glass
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

    def _px0(self, logical):
        return int(round(logical * self._scale))

    def _font(self, key, family, px_size, weight="normal"):
        # Negative sizes specify exact pixels so spacing scales identically across 100%-200% DPI.
        f = tkfont.Font(root=self._root, family=family, size=-max(8, int(round(px_size))), weight=weight)
        self._fonts[key] = f
        return f

    def _cached_photo(self, key, factory):
        if key not in self._photos:
            if len(self._photos) > 128:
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
        # SetWindowRgn reads the previous size until Tk commits this geometry.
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

    def _toggle_compact(self):
        config.update(self.cfg, widget_compact=not bool(self.cfg.get("widget_compact", False)))
        self._build_ui()
        self._place_window()
        self._apply_win32_chrome()
        if self._last_data:
            self._paint(self._last_data, force=True)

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
            # Whole-window alpha lets sharp desktop text bleed through the blur.
            if self._root.attributes("-alpha") != 1:
                self._root.attributes("-alpha", 1)
            tint = min(.99, alpha + .055 * self._hovered) if self._transparency and glass and alpha < 1 else 0
            enabled = winapi.set_widget_backdrop(_get_hwnd(self._root), tint)
            self._acrylic = bool(tint and enabled)
            if glass:
                return
        self._root.attributes("-alpha", alpha if self._transparency else 1)

    def _schedule_hover_check(self, _event):
        if not self._palette.get("glass") or self._hover_check_pending:
            return
        self._hover_check_pending = True
        self._root.after_idle(self._check_hover)

    def _check_hover(self):
        self._hover_check_pending = False
        if not self._palette.get("glass"):
            return
        x, y = self._root.winfo_pointerxy()
        x -= self._root.winfo_rootx()
        y -= self._root.winfo_rooty()
        hovered = 0 <= x < self._root.winfo_width() and 0 <= y < self._root.winfo_height()
        if hovered != self._hovered:
            self._hovered = hovered
            self._apply_opacity()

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
        compact = bool(self.cfg.get("widget_compact", False))
        topmost = bool(self.cfg.get("widget_always_on_top", False))
        cur_alpha = round(float(self.cfg.get("widget_opacity", 0.94)), 2)
        cur_theme = self.cfg.get("widget_theme", "system")

        menu.add_command(label="Open dashboard", command=self._open_dashboard)
        menu.add_command(label="Resume tracking" if paused else "Pause tracking",
                         command=self._toggle_pause)
        menu.add_separator()
        menu.add_command(label=("✓  " if compact else "    ") + "Compact mode",
                         command=self._toggle_compact)
        menu.add_command(label=("✓  " if topmost else "    ") + "Always on top",
                         command=self._toggle_topmost)

        op_menu = tk.Menu(menu, tearoff=0, bg=p["bg"], fg=p["ink"],
                          activebackground=p["accent"], activeforeground=p["accent_text"])
        for val, label in [(1.0, "100%"), (0.94, "94%"), (0.88, "88%"), (0.85, "85%"), (0.75, "75%")]:
            mark = "✓  " if abs(cur_alpha - val) < 0.02 else "    "
            op_menu.add_command(label=mark + label, command=lambda v=val: self._set_opacity(v))
        menu.add_cascade(label="    Opacity", menu=op_menu)

        th_menu = tk.Menu(menu, tearoff=0, bg=p["bg"], fg=p["ink"],
                          activebackground=p["accent"], activeforeground=p["accent_text"])
        themes = list(widget_themes.BUILT_IN.items())
        themes.extend((pack["id"], pack["name"]) for pack in widget_themes.gallery(config.DATA_DIR) if pack["installed"])
        for val, label in themes:
            mark = "✓  " if cur_theme == val else "    "
            th_menu.add_command(label=mark + label, command=lambda v=val: self._set_theme(v))
        th_menu.add_separator()
        th_menu.add_command(label="Browse theme packs…", command=lambda: webbrowser.open(self.url + "?widget-themes=1"))
        menu.add_cascade(label="    Theme", menu=th_menu)

        menu.add_separator()
        menu.add_command(label="    Reset position", command=self._reset_position)
        menu.add_command(label="    Hide widget", command=lambda: self.set_visible(False))
        try:
            if self.quit_app:
                menu.add_separator()
                menu.add_command(label="    Quit Wellbeing", command=self.quit_app)
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _bind_button(self, c, draw_state, cmd):
        c._draw_state = draw_state
        draw_state("normal")
        down = False

        def inside(e):
            w, h = c.winfo_width(), c.winfo_height()
            if not self._palette.get("glass"):
                return 0 <= e.x < w and 0 <= e.y < h
            radius = h / 2
            dx = max(radius - e.x, e.x - (w - radius), 0)
            return dx ** 2 + (e.y - radius) ** 2 <= radius ** 2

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

        c.configure(takefocus=True)
        c.bind("<Enter>", motion)
        c.bind("<Motion>", motion)
        c.bind("<FocusIn>", lambda e: draw_state("hover"))
        c.bind("<FocusOut>", lambda e: draw_state("normal"))
        c.bind("<Leave>", lambda e: draw_state("normal"))
        c.bind("<ButtonPress-1>", press)
        c.bind("<ButtonRelease-1>", release)
        c.bind("<Return>", lambda e: cmd())
        c.bind("<space>", lambda e: cmd())
        return c

    def _make_icon_btn(self, parent, kind, cmd, p, btn_size):
        tk = self._tk
        c = tk.Canvas(parent, width=btn_size, height=btn_size, bg=p["bg"],
                      highlightthickness=0, bd=0, cursor="hand2")
        c._icon_kind = kind
        c._btn_size = btn_size

        def draw_state(state):
            c._btn_state = state
            cur_kind = c._icon_kind
            hover_fill = None
            fg = p["muted"]
            if state == "hover":
                hover_fill = p["surface_hover"]
                fg = p["ink"]
            elif state == "press":
                hover_fill = p["surface_press"]
                fg = p["ink"]
            key = ("icon_btn", p["name"], btn_size, cur_kind, fg, hover_fill)
            def icon():
                if not p.get("glass"):
                    return render_vector_icon(btn_size, cur_kind, fg, p["bg"], hover_fill, radius=btn_size * .34)
                fill = {"normal": p["btn_bg"], "hover": p["btn_hover"], "press": p["btn_press"]}[state]
                if cur_kind == "close" and state != "normal":
                    fill = "#d23843" if state == "hover" else "#942431"
                face = _glass_surface(Image.new("RGBA", (btn_size, btn_size), fill), btn_size / 2, p["bg"])
                size = round(btn_size * .75)
                offset = (btn_size - size) // 2
                face.alpha_composite(render_vector_icon(size, cur_kind, p["ink"]), (offset, offset))
                return face

            photo = self._cached_photo(key, icon)
            c.delete("all")
            c.create_image(btn_size / 2, btn_size / 2, image=photo)

        return self._bind_button(c, draw_state, cmd)

    def _make_pill_button(self, parent, width, height, radius, kind, text, cmd, p, primary=False):
        """Render a crisp rounded button with vector icon, hover and pressed states."""
        tk = self._tk
        font = self._fonts["btn_bold" if primary else "btn"]
        c = tk.Canvas(parent, width=width, height=height, bg=p["bg"],
                      highlightthickness=0, bd=0, cursor="hand2")
        c._btn_text = text
        c._btn_kind = kind
        c._btn_state = "normal"

        def draw_state(state):
            c._btn_state = state
            if primary:
                fill = {"normal": p["accent"], "hover": p["accent_hover"], "press": p["accent_press"]}[state]
                border = None
                fg = p["accent_text"]
            else:
                fill = {"normal": p["btn_bg"], "hover": p["btn_hover"], "press": p["btn_press"]}[state]
                border = p["btn_border"]
                fg = p["ink"]
            key = ("pill_btn", p["name"], width, height, radius, fill, border)
            def button():
                if p.get("glass"):
                    return _glass_surface(Image.new("RGBA", (width, height), fill), radius, p["bg"])
                return render_pill_button(width, height, radius, p["bg"], fill, border=border, border_w=max(1, self._scale * 0.9))

            bg_photo = self._cached_photo(key, button)
            c.delete("all")
            c.create_image(width / 2, height / 2, image=bg_photo)

            icon_sz = max(12, self._px(14))
            gap = self._px(6)
            label_text = _fit_text(c._btn_text, font, width - icon_sz - gap - self._px(16))
            text_w = font.measure(label_text)
            total_w = icon_sz + gap + text_w
            start_x = (width - total_w) / 2
            cy = height / 2

            icon_key = ("btn_icon", p["name"], icon_sz, c._btn_kind, fg, fill)
            icon_photo = self._cached_photo(
                icon_key, lambda: render_vector_icon(icon_sz, c._btn_kind, fg, bg_hex=fill, stroke_scale=1.15)
            )
            if primary:
                c.create_text(start_x + text_w / 2, cy, text=label_text, fill=fg, font=font)
                c.create_image(start_x + text_w + gap + icon_sz / 2, cy, image=icon_photo)
            else:
                c.create_image(start_x + icon_sz / 2, cy, image=icon_photo)
                c.create_text(start_x + icon_sz + gap + text_w / 2, cy, text=label_text, fill=fg, font=font)

        return self._bind_button(c, draw_state, cmd)

    def _build_ui(self):
        tk = self._tk
        self._clear_container()
        self._paint_key = None
        p = _resolve_palette(self.cfg.get("widget_theme", "system"))
        self._palette = p
        self._scale = self._dpi_scale()
        self._body_family, self._display_family = _pick_fonts(self._root)
        # Purge stale photo cache when theme or scale changes markedly.
        cache_sig = (p, round(self._scale, 2))
        if getattr(self, "_cache_sig", None) != cache_sig:
            self._photos.clear()
            self._cache_sig = cache_sig

        s = self._scale
        self._fonts.clear()
        self._font("brand", self._display_family, 15 * s, "bold")
        self._font("pill", self._body_family, 10.5 * s, "bold")
        self._font("hero_label", self._body_family, 11.5 * s, "bold")
        self._font("hero_sub", self._body_family, 11.5 * s, "normal")
        self._font("section", self._display_family, 12.5 * s, "bold")
        self._font("count", self._body_family, 10 * s, "bold")
        self._font("app_name", self._body_family, 12 * s, "normal")
        self._font("app_time", self._body_family, 11.5 * s, "bold")
        self._font("badge", self._display_family, 12.5 * s, "bold")
        self._font("empty_title", self._display_family, 12 * s, "bold")
        self._font("empty_sub", self._body_family, 10.5 * s, "normal")
        self._font("btn", self._body_family, 11.5 * s, "bold")
        self._font("btn_bold", self._body_family, 11.5 * s, "bold")
        self._font("compact_sub", self._body_family, 10.5 * s, "normal")

        # Windows 11 DWM already renders a subtle rounded outer border around DWMWCP_ROUND windows.
        bw = 0 if self._win11_rounded or p.get("glass") else 1
        self._container.configure(bg=p["bg"], highlightbackground=p["border"],
                                  highlightcolor=p["border"], bd=0, highlightthickness=bw)

        if self.cfg.get("widget_compact", False):
            self._build_compact(p)
        else:
            self._build_detailed(p)

    def _inset_panel(self, shell, p, pad_x, pad_y):
        if p.get("glass"):
            rim = self._tk.Canvas(shell, highlightthickness=0, bd=0, width=1, height=1, bg=p["bg"])
            rim.place(x=0, y=0, relwidth=1, relheight=1)
            self._bind_drag_and_menu(rim)

            def resize(event):
                size = event.width, event.height
                if min(size) < 6:
                    return
                rim.photo = self._cached_photo(("rim", size), lambda: _glass_surface(
                    Image.new("RGBA", size, p["bg"]), self._px(30), p["bg"]))
                rim.delete("all")
                rim.create_image(0, 0, anchor="nw", image=rim.photo)

            rim.bind("<Configure>", resize)
        panel = self._tk.Frame(shell, bg=p["bg"])
        panel.pack(fill="both", expand=True, padx=pad_x, pady=pad_y)
        self._bind_drag_and_menu(panel)
        return panel

    def _build_compact(self, p):
        tk = self._tk
        width = self._px(296 if p.get("glass") else 274)
        pad_x = self._px(12)
        pad_y = self._px(10)
        btn_sz = self._px(32 if p.get("glass") else 26)
        btn_gap = self._px(5 if p.get("glass") else 2)
        mid_gap = self._px(11)

        num_font = tkfont.Font(root=self._root, family=self._display_family, size=-self._px(22), weight="bold")
        sub_h = self._fonts["compact_sub"].metrics("linespace")
        text_block_h = num_font.metrics("linespace") + sub_h + self._px(1)
        inner_h = max(text_block_h, btn_sz)
        height = inner_h + pad_y * 2

        shell = tk.Frame(self._container, bg=p["bg"], width=width, height=height)
        shell.pack_propagate(False)
        shell.pack(fill="both", expand=True)
        self._bind_drag_and_menu(shell)

        wrap = self._inset_panel(shell, p, pad_x, pad_y)

        # Pack right icon buttons BEFORE flexible text column so buttons never clip.
        btns = tk.Frame(wrap, bg=p["bg"])
        btns.pack(side="right", anchor="center")
        self._pause_btn_canvas = self._make_icon_btn(btns, "pause", self._toggle_pause, p, btn_sz)
        self._pause_btn_canvas.pack(side="left", padx=(0, btn_gap))
        self._make_icon_btn(btns, "expand", self._toggle_compact, p, btn_sz).pack(side="left", padx=(0, btn_gap))
        self._make_icon_btn(btns, "open", self._open_dashboard, p, btn_sz).pack(side="left")

        mid = tk.Frame(wrap, bg=p["bg"])
        mid.pack(side="left", fill="both", expand=True, padx=(mid_gap, self._px(6)))
        self._bind_drag_and_menu(mid)

        mid_inner = tk.Frame(mid, bg=p["bg"])
        mid_inner.pack(fill="x", expand=True, anchor="w")
        self._bind_drag_and_menu(mid_inner)

        self._root.update_idletasks()
        avail_w = max(40, width - pad_x * 2 - btns.winfo_reqwidth() - mid_gap - self._px(6))
        self._compact_text_w = avail_w

        # Screen-time Canvas (large number + smaller unit letters, matching dashboard hero)
        readout_h = num_font.metrics("linespace") + self._px(2)
        self._compact_readout = tk.Canvas(mid_inner, width=avail_w, height=readout_h,
                                          bg=p["bg"], highlightthickness=0, bd=0)
        self._compact_readout.pack(fill="x", anchor="w")
        self._bind_drag_and_menu(self._compact_readout)
        self._compact_readout.bind("<Double-Button-1>", lambda e: self._open_dashboard())

        self._status_row = tk.Frame(mid_inner, bg=p["bg"])
        self._status_row.pack(fill="x", anchor="w")
        self._status_text = tk.Label(self._status_row, text="Tracking", bg=p["bg"],
                                     fg=p["muted"], font=self._fonts["compact_sub"],
                                     anchor="w", padx=0, pady=0, bd=0)
        self._status_text.pack(side="left")
        for w in (self._status_row, self._status_text):
            self._bind_drag_and_menu(w)

        self._status_width = max(24, avail_w)

        self._app_rows = []
        self._pause_btn_label = None
        self._dash_btn_label = None
        self._hero_canvas = None
        self._root.update_idletasks()
        shell.configure(height=max(height, wrap.winfo_reqheight() + 2 * pad_y))

    def _build_detailed(self, p):
        tk = self._tk
        width = self._px(296)
        pad_x = self._px(16)
        pad_y = self._px(14)
        inner_w = width - pad_x * 2

        shell = tk.Frame(self._container, bg=p["bg"], width=width)
        shell.pack(fill="both", expand=True)
        self._bind_drag_and_menu(shell)

        outer = self._inset_panel(shell, p, pad_x, pad_y)

        # ── Header ──
        hdr = tk.Frame(outer, bg=p["bg"])
        hdr.pack(fill="x", pady=(0, self._px(12)))
        self._bind_drag_and_menu(hdr)

        # Reserve right action icons before left brand + status pill.
        win_btns = tk.Frame(hdr, bg=p["bg"])
        win_btns.pack(side="right", anchor="center")
        hbtn_sz = self._px(32 if p.get("glass") else 26)
        gap = self._px(6 if p.get("glass") else 2)
        self._make_icon_btn(win_btns, "collapse", self._toggle_compact, p, hbtn_sz).pack(side="left", padx=(0, gap))
        self._make_icon_btn(win_btns, "close", lambda: self.set_visible(False), p, hbtn_sz).pack(side="left")

        brand_wrap = tk.Frame(hdr, bg=p["bg"])
        brand_wrap.pack(side="left", anchor="center")
        title_lbl = tk.Label(brand_wrap, text="Wellbeing", bg=p["bg"], fg=p["ink"],
                             font=self._fonts["brand"], padx=0, pady=0, bd=0)
        title_lbl.pack(side="left", padx=(self._px(7), self._px(8)))

        self._header_status_lbl = tk.Label(brand_wrap, text="", bg=p["bg"], fg=p["muted"],
                                           font=self._fonts["pill"], padx=0, pady=0, bd=0)
        self._header_status_lbl.pack(side="left", padx=(self._px(2), 0))

        for w in (brand_wrap, title_lbl, self._header_status_lbl):
            self._bind_drag_and_menu(w)

        self._root.update_idletasks()
        used_hdr = (title_lbl.winfo_reqwidth() + self._px(15)
                    + self._px(2) + win_btns.winfo_reqwidth() + self._px(8))
        self._header_status_w = max(24, inner_w - used_hdr)

        hero_min_h = self._px(124)
        hero_pad_x = self._px(16)
        hero_pad_y = self._px(14)
        label_h = self._fonts["hero_label"].metrics("linespace")
        sub_h = self._fonts["hero_sub"].metrics("linespace")
        big_h = tkfont.Font(root=self._root, family=self._display_family,
                            size=-self._px(38), weight="bold").metrics("linespace")
        hero_h = max(hero_min_h, hero_pad_y * 2 + label_h + self._px(10) + big_h + self._px(4) + sub_h)
        self._hero_w = inner_w
        self._hero_h = hero_h
        self._hero_pad_x = hero_pad_x
        self._hero_pad_y = hero_pad_y
        self._hero_radius = self._px(20)
        self._hero_text_w = inner_w - 2 * hero_pad_x

        self._hero_canvas = tk.Canvas(outer, width=inner_w, height=hero_h,
                                      bg=p["bg"], highlightthickness=0, bd=0, cursor="hand2")
        self._hero_canvas.pack(fill="x", pady=(0, self._px(14)))
        self._bind_drag_and_menu(self._hero_canvas)
        self._hero_canvas.bind("<Double-Button-1>", lambda e: self._open_dashboard())

        # ── Activity breakdown header ──
        sec = tk.Frame(outer, bg=p["bg"])
        sec.pack(fill="x", pady=(0, self._px(8)))
        self._bind_drag_and_menu(sec)

        sec_icon_sz = self._px(14)
        sec_icon = tk.Canvas(sec, width=sec_icon_sz, height=sec_icon_sz,
                             bg=p["bg"], highlightthickness=0, bd=0)
        sec_icon.pack(side="left")
        sec_photo = self._cached_photo(
            ("sec_grid", p["name"], sec_icon_sz),
            lambda: render_vector_icon(sec_icon_sz, "grid", p["accent_tint"], bg_hex=p["bg"], stroke_scale=1.15)
        )
        sec_icon.create_image(sec_icon_sz / 2, sec_icon_sz / 2, image=sec_photo)
        sec_lbl = tk.Label(sec, text="Top apps", bg=p["bg"], fg=p["ink"],
                           font=self._fonts["section"], padx=0, pady=0, bd=0)
        sec_lbl.pack(side="left", padx=(self._px(6), self._px(6)))
        self._count_chip = tk.Canvas(sec, width=self._px(22), height=self._px(18),
                                     bg=p["bg"], highlightthickness=0, bd=0)
        self._count_chip.pack(side="left", pady=(self._px(2), 0))
        for w in (sec_icon, sec_lbl, self._count_chip):
            self._bind_drag_and_menu(w)

        # ── Top 3 apps rows (steady 3-slot container height) ──
        badge_sz = self._px(30)
        bar_h = max(4, self._px(5))
        row_pad_y = self._px(5)
        row_gap_x = self._px(10)
        self._badge_sz = badge_sz
        self._badge_radius = self._px(10)
        self._bar_h = bar_h
        self._row_text_w = max(60, inner_w - badge_sz - row_gap_x)

        rows_holder = tk.Frame(outer, bg=p["bg"])
        self._bind_drag_and_menu(rows_holder)
        self._rows_holder = rows_holder
        self._app_rows = []
        self._row_bars = []
        self._row_bar_widths = []

        name_h = self._fonts["app_name"].metrics("linespace")
        time_h = self._fonts["app_time"].metrics("linespace")
        row_content_h = max(badge_sz, max(name_h, time_h) + self._px(5) + bar_h)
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
            # Reserve duration width BEFORE allocating flexible app name space.
            time_lbl.pack(side="right")
            name_lbl = tk.Label(top_line, text="", bg=p["bg"], fg=p["ink"],
                                font=self._fonts["app_name"], anchor="w", padx=0, pady=0, bd=0)
            name_lbl.pack(side="left", fill="x", expand=True, padx=(0, self._px(8)))

            bar_canvas = tk.Canvas(body, width=self._row_text_w, height=bar_h,
                                   bg=p["bg"], highlightthickness=0, bd=0)
            bar_canvas.pack(fill="x", pady=(self._px(5), 0))

            for w in (rf, swatch, body, top_line, name_lbl, time_lbl, bar_canvas):
                self._bind_drag_and_menu(w)
            self._app_rows.append((rf, swatch, name_lbl, time_lbl))
            self._row_bars.append(bar_canvas)

        # Clean centered empty state matching the dashboard palette
        empty_box = tk.Frame(rows_holder, bg=p["bg"])
        empty_icon_sz = self._px(34)
        empty_ic = tk.Canvas(empty_box, width=empty_icon_sz, height=empty_icon_sz,
                             bg=p["bg"], highlightthickness=0, bd=0)
        empty_ic.pack(pady=(0, self._px(6)))
        ei_bg = _mix(p["accent_tint"], p["bg"], 0.14)
        ei_bg_photo = self._cached_photo(
            ("empty_bg", p["name"], empty_icon_sz),
            lambda: render_app_badge_bg(empty_icon_sz, round(empty_icon_sz * 0.34), ei_bg, p["bg"])
        )
        ei_fg_photo = self._cached_photo(
            ("empty_fg", p["name"], self._px(16)),
            lambda: render_vector_icon(self._px(16), "monitor", p["accent_tint"], bg_hex=ei_bg, stroke_scale=1.15)
        )
        empty_ic.create_image(empty_icon_sz / 2, empty_icon_sz / 2, image=ei_bg_photo)
        empty_ic.create_image(empty_icon_sz / 2, empty_icon_sz / 2, image=ei_fg_photo)
        et = tk.Label(empty_box, text="No activity yet", bg=p["bg"], fg=p["ink"],
                      font=self._fonts["empty_title"], padx=0, pady=0, bd=0)
        et.pack()
        es = tk.Label(empty_box, text="Apps appear here as you work", bg=p["bg"], fg=p["muted"],
                      font=self._fonts["empty_sub"], padx=0, pady=0, bd=0)
        es.pack(pady=(self._px(2), 0))
        for w in (empty_box, empty_ic, et, es):
            self._bind_drag_and_menu(w)
        self._empty_box = empty_box

        # Reserve exact slots height (never shrinks or jumps when apps change)
        rows_holder.pack(fill="x", pady=(0, self._px(14)))

        # ── Bottom controls ──
        btn_h = max(self._px(42 if p.get("glass") else 36), self._fonts["btn"].metrics("linespace") + self._px(16))
        btn_gap = self._px(8)
        btn_r = btn_h / 2 if p.get("glass") else self._px(12)
        bar = tk.Frame(outer, bg=p["bg"])
        bar.pack(fill="x")
        pause_w = max(self._px(96), self._fonts["btn"].measure("Resume") + self._px(44))
        dash_w = max(self._px(124), inner_w - pause_w - btn_gap)
        if dash_w + pause_w + btn_gap > inner_w:
            pause_w = max(self._px(84), (inner_w - btn_gap) * 42 // 100)
            dash_w = inner_w - btn_gap - pause_w

        self._dash_btn_label = self._make_pill_button(
            bar, dash_w, btn_h, btn_r, "arrow", "Open dashboard",
            self._open_dashboard, p, primary=True
        )
        self._dash_btn_label.pack(side="left")

        self._pause_btn_label = self._make_pill_button(
            bar, pause_w, btn_h, btn_r, "pause", "Pause",
            self._toggle_pause, p, primary=False
        )
        self._pause_btn_label.pack(side="right")

        self._root.update_idletasks()
        shell.configure(height=outer.winfo_reqheight() + 2 * pad_y)
        shell.pack_propagate(False)
        self._donut_label = None
        self._total_label = None
        self._pause_btn_canvas = None
        self._status_text = None
        self._status_width = self._hero_text_w

    def _status_info(self, data):
        p = self._palette
        paused = bool(data.get("paused"))
        raw = data.get("status", "starting")
        cur_app = _clean_text(data.get("current_app") or "")
        apps = data.get("apps") or []
        if paused:
            return p["paused"], "Paused", "Tracking paused"
        if raw == "active":
            sub = f"Using {cur_app}" if cur_app else "Tracking active"
            return p["muted"], "Tracking", sub
        if raw == "idle":
            return p["idle"], "Away", "Away · not counting"
        if raw == "excluded":
            return p["paused"], "Excluded", "App excluded"
        if raw == "locked":
            return p["paused"], "Locked", "Screen locked"
        if raw == "error":
            return p["error"], "Unavailable", "Tracking unavailable"
        if raw == "offline":
            return p["paused"], "Offline", "Tracker offline"
        sub = f"{len(apps)} {'app' if len(apps) == 1 else 'apps'} used" if apps else "No activity yet"
        return p["muted"], "Starting", sub

    def _draw_mixed_duration(self, canvas, x, y, seconds, color, max_w, base_px, anchor="nw"):
        """Draw duration with bold larger numerals and smaller unit letters (matching dashboard hero)."""
        parts = _duration_parts(seconds)
        size = int(round(base_px))
        min_size = max(14, self._px(16))
        while size >= min_size:
            num_font = tkfont.Font(root=self._root, family=self._display_family, size=-size, weight="bold")
            unit_font = tkfont.Font(root=self._root, family=self._display_family, size=-max(10, round(size * 0.56)), weight="bold")
            space = max(4, round(size * 0.22))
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
        baseline_y = y + num_asc
        cur_x = x if anchor == "w" else x + (max_w - total_w) / 2
        if anchor == "w":
            baseline_y = y + (num_asc - num_font.metrics("descent")) / 2
        for idx, (num, unit) in enumerate(parts):
            if idx:
                cur_x += space
            canvas.create_text(cur_x, baseline_y, text=num, fill=color, font=num_font, anchor="sw")
            cur_x += num_font.measure(num) + unit_gap
            unit_y = baseline_y - num_font.metrics("descent") + unit_font.metrics("descent")
            canvas.create_text(cur_x, unit_y, text=unit, fill=color, font=unit_font, anchor="sw")
            cur_x += unit_font.measure(unit)
        return num_font.metrics("linespace")

    def _paint_hero(self, data, hero_sub, paused):
        p = self._palette
        c = self._hero_canvas
        c.delete("all")
        hero_key = ("hero_card", p["name"], self._hero_w, self._hero_h, self._hero_radius, paused)
        bg_photo = self._cached_photo(
            hero_key,
            lambda: render_hero_card(self._hero_w, self._hero_h, self._hero_radius, p, paused=paused)
        )
        c.create_image(0, 0, image=bg_photo, anchor="nw")

        x = self._hero_pad_x
        y = self._hero_pad_y
        # Small monitor icon + "Screen time" label
        ic_sz = max(12, self._px(14))
        ic_key = ("hero_mon", p["name"], ic_sz, paused)
        ic_photo = self._cached_photo(
            ic_key,
            lambda: render_vector_icon(ic_sz, "monitor", p["hero_ink"], stroke_scale=1.15)
        )
        lbl_font = self._fonts["hero_label"]
        lbl_h = lbl_font.metrics("linespace")
        lbl_txt = _fit_text("Screen time", lbl_font, self._hero_text_w - ic_sz - self._px(6))
        left = (self._hero_w - lbl_font.measure(lbl_txt) - ic_sz - self._px(6)) / 2
        c.create_image(left + ic_sz / 2, y + lbl_h / 2, image=ic_photo)
        c.create_text(left + ic_sz + self._px(6), y + lbl_h / 2, text=lbl_txt,
                      fill=p["hero_ink"], font=lbl_font, anchor="w")

        # Large screen-time total with smaller units (vertically balanced inside hero card)
        sub_font = self._fonts["hero_sub"]
        sub_h = sub_font.metrics("linespace")
        num_y = y + lbl_h + self._px(12)
        num_h = self._draw_mixed_duration(
            c, x, num_y, float(data.get("total", 0)),
            p["hero_ink"], self._hero_text_w, self._px(38)
        )

        # Current active application or tracking status
        sub_y = min(self._hero_h - self._hero_pad_y - sub_h, num_y + num_h + self._px(2))
        sub_txt = _fit_text(hero_sub, sub_font, self._hero_text_w)
        c.create_text(self._hero_w / 2, sub_y + sub_h / 2, text=sub_txt,
                      fill=p["hero_muted"], font=sub_font, anchor="center")

    def _paint_count_chip(self, count):
        p = self._palette
        c = self._count_chip
        text = str(count)
        font = self._fonts["count"]
        tw = font.measure(text)
        cw = max(self._px(20), tw + self._px(10))
        ch = max(self._px(17), font.metrics("linespace") + self._px(3))
        c.configure(width=cw, height=ch)
        key = ("count_chip", p["name"], cw, ch)
        bg_photo = self._cached_photo(
            key, lambda: render_pill_button(cw, ch, ch * 0.48, p["bg"], p["soft"])
        )
        c.delete("all")
        c.create_image(cw / 2, ch / 2, image=bg_photo)
        c.create_text(cw / 2, ch / 2, text=text, fill=p["muted"], font=font)

    def _paint(self, data, force=False):
        expected = _resolve_palette(self.cfg.get("widget_theme", "system"))
        if expected != self._palette:
            self._build_ui()
            self._place_window()
            self._apply_win32_chrome()
            force = True

        p = self._palette
        compact = bool(self.cfg.get("widget_compact", False))
        total = float(data.get("total", 0))
        apps = list(data.get("apps") or [])
        paused = bool(data.get("paused"))
        status_color, pill_text, hero_sub = self._status_info(data)

        # Skip expensive redraws when visible state has not changed.
        top_sig = tuple((str(a.get("name", "")), int(round(a.get("seconds", 0) / 5)), a.get("icon")) for a in apps[:3])
        paint_key = (p["name"], compact, fmt_duration(total), pill_text, hero_sub, paused, len(apps), top_sig)
        if not force and paint_key == self._paint_key:
            return
        self._paint_key = paint_key

        if compact:
            # Readout with smaller unit letters
            rc = self._compact_readout
            rc.delete("all")
            rh = int(rc["height"])
            self._draw_mixed_duration(rc, 0, rh / 2, total, p["ink"], self._compact_text_w, self._px(22), anchor="w")

            _fit_label(self._status_text, hero_sub, self._status_width)

            if self._pause_btn_canvas is not None:
                self._pause_btn_canvas._icon_kind = "play" if paused else "pause"
                self._pause_btn_canvas._draw_state(self._pause_btn_canvas._btn_state)
            return

        # ── Detailed mode ──
        self._header_status_lbl.configure(fg=status_color)
        _fit_label(self._header_status_lbl, pill_text, self._header_status_w)

        # Lavender hero card
        self._paint_hero(data, hero_sub, paused)

        # Count chip
        self._paint_count_chip(len(apps))

        # Top 3 app rows
        self._dynamic_photos.clear()
        if not apps:
            for rf, *_ in self._app_rows:
                rf.pack_forget()
            self._empty_box.place(relx=0.5, rely=0.5, anchor="center")
        else:
            self._empty_box.place_forget()
            max_sec = max(1.0, max(float(a.get("seconds", 0)) for a in apps[:3]))
            bsz = self._badge_sz
            br = self._badge_radius
            for idx, (rf, swatch, name_lbl, time_lbl) in enumerate(self._app_rows):
                bar_canvas = self._row_bars[idx]
                if idx < len(apps):
                    app = apps[idx]
                    raw_name = _clean_text(app.get("name", "")) or "App"
                    sec = float(app.get("seconds", 0))
                    color = p["other"] if paused else p["series"][idx % len(p["series"])]

                    # Pastel rounded-square icon badge matching .badge in app.css
                    badge_bg = _mix(color, p["bg"], 0.16)
                    badge_fg = _mix(color, p["ink"], 0.68)
                    b_key = ("app_badge", p["name"], bsz, br, badge_bg)
                    b_photo = self._cached_photo(
                        b_key, lambda bbg=badge_bg: render_app_badge_bg(bsz, br, bbg, p["bg"])
                    )
                    initial = (raw_name[:1].upper() if raw_name else "?")
                    swatch.delete("all")
                    swatch.create_image(bsz / 2, bsz / 2, image=b_photo)
                    logo = app.get("icon", "")
                    photo = None
                    if isinstance(logo, str) and logo.startswith("data:image/png;base64,") and len(logo) < 24000:
                        def make_logo():
                            raw = base64.b64decode(logo.split(",", 1)[1], validate=True)
                            with Image.open(BytesIO(raw), formats=["PNG"]) as image:
                                if max(image.size) > 64:
                                    raise ValueError("Invalid icon dimensions")
                                size = self._px(20)
                                ratio = size / max(image.size)
                                dims = tuple(max(1, round(x * ratio)) for x in image.size)
                                return image.convert("RGBA").resize(dims, Image.Resampling.LANCZOS)
                        try:
                            photo = self._cached_photo(("logo", bsz, logo), make_logo)
                        except (ValueError, OSError, Image.DecompressionBombError):
                            pass
                    swatch.logo = photo
                    if photo:
                        swatch.create_image(bsz / 2, bsz / 2, image=photo)
                    else:
                        swatch.create_text(bsz / 2, bsz / 2, text=initial, fill=badge_fg, font=self._fonts["badge"])

                    # Duration first (reserves exact width before truncating app name)
                    time_lbl.configure(text=fmt_duration(sec))
                    time_w = time_lbl.winfo_reqwidth()
                    _fit_label(name_lbl, raw_name, self._row_text_w - time_w - self._px(8))

                    # Rounded progress bar matching .track / .fill in app.css
                    ratio = max(0.0, min(1.0, sec / max_sec))
                    bar_img = render_progress_bar(self._row_text_w, self._bar_h, ratio, p["track"], color, p["bg"])
                    bar_photo = ImageTk.PhotoImage(bar_img, master=self._root)
                    self._dynamic_photos[f"bar_{idx}"] = bar_photo
                    bar_canvas.delete("all")
                    bar_canvas.create_image(0, 0, image=bar_photo, anchor="nw")
                    rf.pack(fill="x")
                else:
                    rf.pack_forget()

        # Pause / Resume secondary pill button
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
