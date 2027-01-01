"""Poll the foreground window and record only real, present screen time."""
import logging
import threading
import time

from datetime import datetime, timedelta
from . import config
from .classify import BROWSERS, classify

log = logging.getLogger(__name__)


class Tracker:
    def __init__(self, store, system, reports, cfg, clock=time.time):
        self.store, self.system, self.reports, self.cfg = store, system, reports, cfg
        self.icon_attempts = {}
        self.pending_icons = {}
        self.clock = clock
        self.paused = False
        self.status = "starting"
        self.current = None  # (key, row id)
        self.current_app = ""
        self.current_site = ""
        self.last_tick = None
        self.first_row = None
        self.last_present = None  # last moment with input or call/video
        self.stop_event = threading.Event()
        self.state_lock = threading.RLock()
        self.site_source = "none"
        self.pruned = None

    def set_paused(self, value):
        with self.state_lock:
            self.paused = value
            if value:
                self.reports.clear()
                self.pending_icons.clear()
                self._stop("paused")
            elif self.status == "paused":
                self._stop("starting")

    def tick(self):
        with self.state_lock:
            self._tick()

    def _tick(self):
        now = self.clock()
        days = self.cfg.get("retention_days", 0)
        if days:
            today = datetime.fromtimestamp(now).date()
            if self.pruned != (today, days):
                cutoff = datetime.combine(today - timedelta(days=days-1), datetime.min.time())
                self.store.prune(cutoff.timestamp())
                self.icon_attempts.clear()
                self.pruned = (today, days)
        previous, self.last_tick = self.last_tick, now
        # A long gap means sleep or hibernation: never count it.
        contiguous = previous is not None and 0 <= now - previous <= max(10, 3 * self.cfg["poll_seconds"])
        if not contiguous:
            self._stop("starting")

        if self.paused:
            return self._stop("paused")
        window = self.system.foreground()
        if window is None:
            return self._stop("locked")

        exe = window[0].casefold()
        if exe in self.cfg.get("ignored_apps", ()):
            return self._stop("excluded")
        app, title, site, estimated, audible = classify(*window[:3], self.reports)
        source = "none"
        if exe in BROWSERS:
            report = self.reports.recent(exe)
            if report and report[-1]:
                return self._stop("excluded")
            if not estimated and config.excluded(site, self.cfg):
                return self._stop("excluded")
            if estimated:
                # Unverified pages never persist raw browser titles.
                title = ""
                if (not self.cfg.get("estimate_sites") or not self.cfg["store_titles"]
                        or self.cfg.get("ignored_domains")):
                    site, estimated = "", False
            if not self.cfg.get("store_domains", True):
                site, estimated, title = "", False, ""
            if site:
                source = "private" if site == "Private browsing" else (
                    "estimated" if estimated else "extension")
        idle = self.system.idle_seconds()
        limit = self.cfg["idle_minutes"] * 60
        passive = idle < self.cfg["passive_cap_minutes"] * 60 and (
            audible or (idle >= limit and self.system.passive_activity()))

        if idle >= limit and not passive:
            if self.status == "active":
                # Take back the idle minutes already counted, but keep call/video time.
                away_since = now - idle
                if self.last_present:
                    away_since = max(away_since, self.last_present)
                self.store.trim_after(away_since, self.first_row)
                self.icon_attempts.clear()
            return self._stop("idle")

        # When audio stops, earlier passive credit remains valid even if the
        # last keyboard event predates the start of playback.
        present = now if passive else now - idle
        self.last_present = now if self.last_present is None else max(self.last_present, present)
        if not self.cfg["store_titles"]:
            title = ""
        key = (app, title, site, estimated)
        if self.current and self.current[0] == key:
            self.store.extend(self.current[1], now)
        else:
            start = previous if contiguous and self.status == "active" else now
            self.current = (key, self.store.add(start, now, *key))
            if self.first_row is None:
                self.first_row = self.current[1]
        if len(window) > 3 and now >= self.icon_attempts.get((app, window[3]), 0):
            from .icons import app_icon
            if len(self.icon_attempts) >= 128:
                self.icon_attempts.pop(next(iter(self.icon_attempts)))
            icon = app_icon(window[3])
            self.icon_attempts[(app, window[3])] = float("inf") if icon else now + 300
            self.store.save_icon("app", app, icon)
        if source == "extension" and exe in self.pending_icons:
            host, png = self.pending_icons.pop(exe)
            if site == host:
                self.store.save_icon("site", host, png)
        self.site_source = source
        self.current_app = app
        self.current_site = site
        self.status = "active"

    def _stop(self, status):
        self.site_source = "none"
        self.last_present = self.first_row = None
        self.status = status
        self.current = None
        self.current_app = ""
        self.current_site = ""

    def run(self):
        while not self.stop_event.wait(self.cfg["poll_seconds"]):
            try:
                self.tick()
            except Exception:
                with self.state_lock:
                    self._stop("error")
                log.exception("tracking tick failed")
