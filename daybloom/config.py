"""Paths and settings. New profiles live in %LOCALAPPDATA%\\Daybloom."""
import json
import os
import re
import tempfile
from contextlib import contextmanager
import threading
from pathlib import Path

from . import widget_themes


def data_directory(env):
    override = env.get("DAYBLOOM_DATA") or env.get("WELLBEING_DATA")
    if override:
        return Path(override)
    root = Path(env.get("LOCALAPPDATA") or Path.home())
    current, previous = root / "Daybloom", root / "Wellbeing"
    # Never split an existing SQLite profile across two directories.
    return previous if previous.is_dir() and not current.exists() else current


DATA_DIR = data_directory(os.environ)
DB_PATH = DATA_DIR / "activity.db"
CONFIG_PATH = DATA_DIR / "config.json"
LOG_PATH = DATA_DIR / "daybloom.log"

_save_lock = threading.Lock()

DEFAULTS = {
    "port": 8765,
    "idle_minutes": 3,           # no keyboard/mouse for this long = away
    "passive_cap_minutes": 120,  # max time a call/video counts without any input
    "poll_seconds": 1,
    "store_titles": False,
    "store_domains": True,
    "estimate_sites": False,
    "widget_shortcut": False,
    "ignored_apps": [],
    "ignored_domains": [],
    "retention_days": 0,
    "startup_configured": False,
    "show_widget": True,         # Show floating desktop widget on launch
    "widget_always_on_top": False,
    "widget_compact": True,
    "widget_layout": None,       # "minimal", "compact", or "detailed"; None maps widget_compact
    "widget_opacity": 0.94,
    "widget_theme": "system",    # "system", "dark", or "light"
    "widget_x": None,
    "widget_y": None,
}



FLAGS = {"store_titles", "store_domains", "estimate_sites", "widget_shortcut"}
LIMITS = {"idle_minutes": 120, "passive_cap_minutes": 1440, "retention_days": 36500}
LISTS = {"ignored_apps", "ignored_domains"}
EDITABLE = FLAGS | LIMITS.keys() | LISTS


def validate(patch):
    if not isinstance(patch, dict) or patch.keys() - EDITABLE:
        raise ValueError("Unknown setting")
    result = dict(patch)
    for key, val in patch.items():
        if key in FLAGS and type(val) is not bool:
            raise ValueError(key)
        if key in LIMITS and (type(val) is not int or not int(key != "retention_days") <= val <= LIMITS[key]):
            raise ValueError(key)
        if key in LISTS:
            if not isinstance(val, list) or len(val) > 200:
                raise ValueError(key)
            names = []
            for item in val:
                if not isinstance(item, str):
                    raise ValueError(key)
                name = item.strip().casefold()
                if key == "ignored_domains":
                    name = name.rstrip(".").removeprefix("www.").encode("idna").decode()
                    if not re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)*", name):
                        raise ValueError(key)
                elif not name.endswith(".exe") or any(c in name for c in '\\/:*?"<>|'):
                    raise ValueError(key)
                if not 1 <= len(name) <= 253:
                    raise ValueError(key)
                names.append(name)
            result[key] = list(dict.fromkeys(names))
    return result


def _check_local(cfg):
    for field in ("show_widget", "widget_always_on_top", "widget_compact", "startup_configured"):
        if type(cfg[field]) is not bool:
            raise ValueError(field)
    for field in ("widget_x", "widget_y"):
        val = cfg[field]
        if val is not None and (type(val) is not int or abs(val) > 1_000_000):
            raise ValueError(field)
    layout = cfg.get("widget_layout")
    if layout is not None and layout not in ("minimal", "compact", "detailed"):
        raise ValueError("widget_layout")
    opacity = cfg["widget_opacity"]
    if type(opacity) not in (int, float) or not .75 <= opacity <= 1:
        raise ValueError("widget_opacity")
    theme = cfg["widget_theme"]
    if not widget_themes.valid_id(theme) or (theme not in widget_themes.BUILT_IN
                                            and widget_themes.read(widget_themes.CATALOG, theme) is None):
        raise ValueError("widget_theme")


@contextmanager
def _writer():
    """Serialize read/modify/replace even when the standalone widget is running."""
    with _save_lock:
        if os.name != "nt":
            yield
            return
        import msvcrt
        with (DATA_DIR / "config.lock").open("a+b") as guard:
            guard.seek(0)
            msvcrt.locking(guard.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                msvcrt.locking(guard.fileno(), msvcrt.LK_UNLCK, 1)


def load():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    cfg = dict(DEFAULTS)
    if CONFIG_PATH.exists():
        raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
        if not isinstance(raw, dict):
            raise ValueError("Invalid config.json")
        cfg.update(raw)
        if "widget_layout" not in raw:
            # Preserve existing 1.8 layout preference when upgrading.
            cfg["widget_layout"] = "compact" if bool(raw.get("widget_compact", False)) else "detailed"
        _check_local(cfg)
        cfg.update(validate({k: cfg[k] for k in EDITABLE}))
        if type(cfg["poll_seconds"]) not in (int, float) or not 0 < cfg["poll_seconds"] <= 60:
            raise ValueError("poll_seconds")
    else:
        update(cfg)
    cfg["port"] = 8765
    return cfg


def update(cfg, **changes):
    """Publish changes only after a successful write. Preserve unrelated disk fields."""
    with _writer():
        disk = {**DEFAULTS, **cfg}
        if CONFIG_PATH.exists():
            existing = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
            if not isinstance(existing, dict):
                raise ValueError("Invalid config.json")
            disk.update(existing)
        disk.update(changes)
        disk["port"] = 8765
        _check_local(disk)
        disk.update(validate({k: disk[k] for k in EDITABLE}))
        f = tempfile.NamedTemporaryFile(mode="w", encoding="utf8", dir=DATA_DIR,
                                        suffix=".tmp", delete=False)
        tmp = Path(f.name)
        try:
            with f:
                json.dump(disk, f, indent=2, allow_nan=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, CONFIG_PATH)
        finally:
            tmp.unlink(missing_ok=True)
        cfg.update({key: disk[key] for key in changes})


def excluded(domain, cfg):
    host = domain.casefold().rstrip(".")
    return any(host == d or host.endswith("." + d) for d in cfg.get("ignored_domains", ()))
