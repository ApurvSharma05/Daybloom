"""Install portable, data-only themes alongside the user's Daybloom preferences."""
import json
import math
import re
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile


CATALOG = Path(__file__).with_name("widget_themes")
BUILT_IN = {"system": "System", "light": "Light", "dark": "Dark"}
MAX_PACK_BYTES = 4096
FIELDS = {"type", "version", "id", "name", "description", "surface", "ink", "muted", "accent", "border",
          "hover", "hero", "opacity", "glass"}


def valid_id(key):
    return (isinstance(key, str) and bool(re.fullmatch(r"[a-z][a-z0-9-]{0,23}", key))
            and not re.fullmatch(r"con|prn|aux|nul|com[1-9]|lpt[1-9]", key))


def luminance(hex_color):
    channels = [int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = [c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in channels]
    return .2126 * r + .7152 * g + .0722 * b


def contrast(a, b):
    low, high = sorted((luminance(a), luminance(b)))
    return (high + .05) / (low + .05)


def validate(theme):
    if (not isinstance(theme, dict) or theme.keys() != FIELDS
            or theme["type"] not in ("daybloom-widget-theme", "wellbeing-widget-theme")
            or type(theme["version"]) is not int or theme["version"] != 1 or not valid_id(theme["id"])
            or theme["id"] in BUILT_IN):
        raise ValueError("Invalid theme pack")
    for key, size in (("name", 30), ("description", 100)):
        if (not isinstance(theme[key], str) or not 1 <= len(theme[key]) <= size
                or not all(char.isprintable() for char in theme[key])):
            raise ValueError("Invalid theme label")
    hero = theme["hero"]
    if not isinstance(hero, list) or len(hero) != 3:
        raise ValueError("A theme needs three hero colors")
    palette = [theme[field] for field in ("surface", "ink", "muted", "accent", "border", "hover")] + hero
    if any(not isinstance(color, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", color) for color in palette):
        raise ValueError("Invalid theme color")
    if any(contrast(theme[text], bg) < 4.5 for text in ("ink", "muted") for bg in [theme["surface"], theme["hover"], *hero]):
        raise ValueError("Theme text needs more contrast")
    if (type(theme["opacity"]) not in (int, float) or not math.isfinite(theme["opacity"])
            or not .85 <= theme["opacity"] <= 1 or type(theme["glass"]) is not bool):
        raise ValueError("Invalid theme finish")
    return dict(theme, type="daybloom-widget-theme")


@lru_cache(maxsize=40)
def _read(path, _modified):
    with path.open("rb") as source:
        raw = source.read(MAX_PACK_BYTES + 1)
    if len(raw) > MAX_PACK_BYTES:
        raise ValueError("Theme pack is too large")
    result = validate(json.loads(raw))
    if result["id"] != path.stem:
        raise ValueError("Theme file and ID differ")
    return result


def read(directory, key):
    if not valid_id(key):
        return None
    try:
        path = directory / (key + ".json")
        return _read(path, path.stat().st_mtime_ns)
    except (OSError, ValueError, RecursionError):
        return None


def installed(root, key):
    local = read(root / "widget-themes", key)
    # Keep the installed Glass palette in sync with the native acrylic renderer.
    if key == "glass" and local:
        return read(CATALOG, key) or local
    return local


def gallery(root):
    library = root / "widget-themes"
    keys = sorted({p.stem for folder in (CATALOG, library) for p in folder.glob("*.json")})
    rows = []
    for key in keys:
        local = installed(root, key)
        pack = local or read(CATALOG, key)
        if pack:
            rows.append({**pack, "installed": local is not None})
    return rows


def install(root, pack):
    pack = validate(pack)
    folder = root / "widget-themes"
    folder.mkdir(parents=True, exist_ok=True)
    output = NamedTemporaryFile(dir=folder, delete=False)
    temp = Path(output.name)
    try:
        with output:
            output.write(json.dumps(pack, ensure_ascii=False, indent=2).encode("utf-8"))
        temp.replace(folder / (pack["id"] + ".json"))
    finally:
        temp.unlink(missing_ok=True)
    return pack
