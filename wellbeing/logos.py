"""Local-only badge sources shared by the dashboard, popup and widget."""
import base64
import sys
from functools import lru_cache
from io import BytesIO
from pathlib import Path

from PIL import Image

BRANDS = Path(__file__).with_name("web") / "brands"
PNG = "data:image/png;base64,"
MAX_UPLOAD = 16384

# Only these constant filenames can be resolved. Never turn a report into a path.
APP = {
    "whatsapp.root": "whatsapp", "whatsapp desktop": "whatsapp",
    "daybloom": "wellbeing", "digital wellbeing": "wellbeing", "wellbeing": "wellbeing",
    "claude": "claude-ai", "vs code": "visual-studio-code", "visual studio code": "visual-studio-code",
    "google chrome": "google-chrome", "chrome": "google-chrome", "mozilla firefox": "firefox",
    "microsoft edge": "microsoft-edge", "microsoft teams": "microsoft-teams",
    "word": "microsoft-word", "excel": "microsoft-excel", "powerpoint": "microsoft-powerpoint",
    "github desktop": "github", "google drive": "google-drive", "telegram desktop": "telegram",
    **{s: s for s in ("brave", "spotify", "discord", "slack", "steam", "python", "zoom",
                      "chatgpt", "telegram", "whatsapp", "notion", "figma", "firefox", "netflix")},
}
SITE = {
    **{s + ".com": s for s in ("youtube", "spotify", "github", "reddit", "discord", "instagram",
                               "google", "netflix", "linkedin", "chatgpt", "facebook", "whatsapp",
                               "x", "leetcode", "slack", "amazon", "figma", "openai", "brave", "chess")},
    "claude.ai": "claude-ai", "microsoft.com": "microsoft", "docs.google.com": "google-docs",
    "drive.google.com": "google-drive", "mail.google.com": "gmail", "gmail.com": "gmail",
    "gemini.google.com": "google-gemini", "notion.so": "notion", "twitch.tv": "twitch",
    "web.telegram.org": "telegram", "zoom.us": "zoom", "teams.microsoft.com": "microsoft-teams",
    "store.steampowered.com": "steam", "python.org": "python", "open.spotify.com": "spotify",
    "web.whatsapp.com": "whatsapp", "music.youtube.com": "youtube-music", "amazon.in": "amazon",
}


def png_uri(raw):
    return PNG + base64.b64encode(raw).decode("ascii")


def _thumbnail(source, limit):
    with Image.open(source, formats=["PNG"]) as image:
        if max(image.size) > limit or getattr(image, "is_animated", False):
            raise ValueError("Unsupported icon")
        rgba = image.convert("RGBA")
        rgba.thumbnail((40, 40), Image.Resampling.LANCZOS)
        if not rgba.getbbox():
            raise ValueError("Empty icon")
        rgba.info.clear()
        out = BytesIO()
        rgba.save(out, "PNG")
        return out.getvalue()


def decode_favicon(encoded):
    """Re-encode only small, static PNGs. No remote URLs, SVG or metadata."""
    if not isinstance(encoded, str) or len(encoded) > MAX_UPLOAD * 4 // 3 + 4:
        raise ValueError("Invalid favicon")
    raw = base64.b64decode(encoded, validate=True)
    if (len(raw) > MAX_UPLOAD or raw[:8] != b"\x89PNG\r\n\x1a\n"
            or raw[12:16] != b"IHDR" or not 1 <= int.from_bytes(raw[16:20], "big") <= 64
            or not 1 <= int.from_bytes(raw[20:24], "big") <= 64):
        raise ValueError("Invalid PNG")
    try:
        return _thumbnail(BytesIO(raw), 64)
    except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError("Malformed favicon") from exc


@lru_cache(maxsize=64)
def _bundled(slug):
    try:
        return png_uri(_thumbnail(BRANDS / (slug + ".png"), 2048))
    except (OSError, ValueError):
        return None


def fallback(kind, name):
    key = name.strip().casefold()
    if kind == "site":
        # Use the most specific known domain and only cross whole DNS labels.
        while "." in key:
            if key in SITE:
                return _bundled(SITE[key])
            key = key.split(".", 1)[1]
        return None
    if key in APP:
        return _bundled(APP[key])
    if sys.platform == "win32":
        from .icons import installed_icon
        raw = installed_icon(key)
        if raw:
            return png_uri(raw)
    return None
