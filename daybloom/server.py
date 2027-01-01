"""Dashboard server, bound to 127.0.0.1 only."""
import json
import re
import sqlite3
import threading
import time
from contextlib import closing
from datetime import date, datetime, timedelta
from . import config, logos, widget_themes, __version__
from .categories import CATEGORIES
from .classify import BROWSERS
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .storage import MAX_BACKUP_BYTES, calendar_totals, summary

_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
MAX_CALENDAR_DAYS = 366

WEB = Path(__file__).parent / "web"
FILES = {"/cloud.png": ("cloud.png", "image/png"), "/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
         "/app.css": ("app.css", "text/css"), "/favicon.svg": ("favicon.svg", "image/svg+xml")}


def make_server(port, store, tracker, reports, widget=None):
    export_slot = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        timeout = 4

        def log_message(self, *args):
            pass

        def _send(self, code, body=b"", kind="application/json", request_icon=False):
            self.send_response(code)
            self.send_header("Content-Type", kind if kind.startswith("image/") else kind + "; charset=utf-8")
            self.send_header("Connection", "close")
            if body is None:
                self.send_header("Transfer-Encoding", "chunked")
            elif code != 204:
                self.send_header("Content-Length", str(len(body)))
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            # The page may only talk to this server: no outside requests possible.
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'; form-action 'none'")
            if request_icon:
                header = "X-Wellbeing-Icon" if "X-Wellbeing" in self.headers else "X-Daybloom-Icon"
                self.send_header(header, "1")
            self.end_headers()
            if body is not None:
                self.wfile.write(body)

        def _export(self, kind):
            if not export_slot.acquire(blocking=False):
                return self._send(409)
            try:
                with closing(store.export_chunks(kind)) as chunks:
                    first = next(chunks)
                    self._send(200, None, "text/csv" if kind == "csv" else "application/json")
                    try:
                        self._chunk(first)
                        for chunk in chunks:
                            self._chunk(chunk)
                        self._chunk(b"")
                    except (OSError, sqlite3.Error):
                        # Leave the response incomplete so a partial download fails.
                        self.close_connection = True
            finally:
                export_slot.release()

        def _chunk(self, payload):
            self.wfile.write(f"{len(payload):x}\r\n".encode() + payload + b"\r\n")

        def _json(self, data, code=200):
            self._send(code, json.dumps(data).encode())

        def _local(self):
            # Blocks DNS-rebinding: a website cannot read your data through your browser.
            p = self.server.server_address[1]
            return len(self.headers.get_all("Host", [])) == 1 and self.headers.get("Host") in (f"127.0.0.1:{p}", f"localhost:{p}")

        def do_GET(self):
            if not self._local():
                return self._send(403)
            try:
                url = urlsplit(self.path)
            except ValueError:
                return self._send(400)
            if url.path == "/api/health":
                # Older extension builds check the exact service ID before reporting.
                legacy = ("X-Daybloom" not in self.headers and
                          (self.headers.get("Origin", "").startswith(("chrome-extension://", "moz-extension://"))
                           or self.headers.get("Sec-Fetch-Site") == "cross-site"
                           or self.headers.get("Sec-Fetch-Mode") == "cors"))
                return self._json({"app": "wellbeing" if legacy else "daybloom",
                                   "version": __version__, "paused": tracker.paused})
            if url.path in FILES:
                name, kind = FILES[url.path]
                return self._send(200, (WEB / name).read_bytes(), kind)
            if url.path == "/api/settings":
                with tracker.state_lock:
                    values = {k: tracker.cfg.get(k, config.DEFAULTS[k]) for k in config.EDITABLE}
                return self._json(values)
            if url.path == "/api/extension/summary":
                browser = parse_qs(url.query).get("browser", [""])[0].casefold()
                if browser not in BROWSERS:
                    browser = None
                with tracker.state_lock:
                    store_domains = bool(tracker.cfg.get("store_domains", True))
                    paused = tracker.paused
                    status = tracker.status
                    site_source = tracker.site_source
                    current_app = tracker.current_app
                    rep = reports.recent(browser) if browser is not None else reports.recent()
                    cur_private = False
                    cur_excluded = False
                    cur_audible = False
                    cur_domain = ""
                    report_age = None
                    if rep is not None:
                        at, _, r_domain, r_audible, r_private, r_excluded = rep
                        report_age = round(max(0.0, time.monotonic() - at), 1)
                        cur_private = bool(r_private)
                        cur_excluded = bool(r_excluded)
                        cur_audible = bool(r_audible) and not (cur_private or cur_excluded or paused)
                        if (not paused and not cur_private and not cur_excluded
                                and store_domains and r_domain and not config.excluded(r_domain, tracker.cfg)):
                            cur_domain = r_domain
                    elif (not paused and store_domains and tracker.current_site
                          and tracker.current_site != "Private browsing"
                          and not config.excluded(tracker.current_site, tracker.cfg)):
                        cur_domain = tracker.current_site
                ext_data = store.extension_summary(current_domain=cur_domain)
                if not store_domains:
                    ext_data["sites"] = []
                    ext_data["sites_count"] = 0
                    ext_data["current_domain_seconds"] = 0.0
                ext_data.update(
                    version=__version__,
                    status=status,
                    paused=paused,
                    site_source=site_source,
                    current_app=current_app,
                    current_domain=cur_domain,
                    current_private=cur_private,
                    current_excluded=cur_excluded,
                    current_audible=cur_audible,
                    report_age_seconds=report_age,
                    extension_connected=report_age is not None,
                    store_domains=store_domains,
                )
                store.add_logos(ext_data, tracker.cfg)
                return self._json(ext_data)
            if url.path == "/api/calendar":
                params = parse_qs(url.query, keep_blank_values=True)
                raw_from = params.get("from", [])
                raw_to = params.get("to", [])
                if len(raw_from) != 1 or len(raw_to) != 1:
                    return self._send(400)
                if not (_ISO_DATE.fullmatch(raw_from[0]) and _ISO_DATE.fullmatch(raw_to[0])):
                    return self._send(400)
                try:
                    first = date.fromisoformat(raw_from[0])
                    last = date.fromisoformat(raw_to[0])
                except ValueError:
                    return self._send(400)
                if first > last or (last - first).days + 1 > MAX_CALENDAR_DAYS:
                    return self._send(400)
                return self._json(calendar_totals(store, first, last))
            if url.path == "/api/summary":
                name = parse_qs(url.query).get("range", ["today"])[0]
                if name not in ("today", "yesterday", "week", "month"):
                    name = "today"
                data = summary(store, name)
                data["category_options"] = CATEGORIES
                with tracker.state_lock:
                    data.update(version=__version__, status=tracker.status, paused=tracker.paused,
                                extension_connected=bool(reports.recent()), site_source=tracker.site_source,
                                current_app=tracker.current_app)
                store.add_logos(data, tracker.cfg)
                if hasattr(self.server, "startup_status"):
                    data["startup"] = self.server.startup_status()
                if widget is not None:
                    data["widget_visible"] = widget.visible
                return self._json(data)
            self._send(404)

        def _allow_icon(self, browser, domain):
            return (browser in BROWSERS and browser != "firefox.exe" and not tracker.paused
                    and browser not in tracker.cfg.get("ignored_apps", ())
                    and tracker.cfg.get("store_domains", True) and not config.excluded(domain, tracker.cfg)
                    and "." in domain and re.fullmatch(r"[a-z0-9._-]{1,253}", domain))

        def _authorize_post(self):
            if not self._local():
                return False
            origin = self.headers.get("Origin", "")
            own = f"http://{self.headers.get('Host')}"
            extension = re.fullmatch(r"chrome-extension://[a-p]{32}|moz-extension://[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", origin)
            tokens = self.headers.get_all("X-Daybloom", []) + self.headers.get_all("X-Wellbeing", [])
            if (tokens != ["1"]
                    or len(self.headers.get_all("Origin", [])) != 1):
                return False
            if self.path in ("/api/tab", "/api/favicon"):
                if not extension:
                    return False
            elif origin != own and not (extension and self.path == "/api/pause"):
                return False
            return True

        def do_POST(self):
            # Drain a bounded body before closing the socket. On Windows, leaving
            # POST data unread can turn a 403 into a connection reset.
            authorized = self._authorize_post()
            try:
                if "Transfer-Encoding" in self.headers or len(self.headers.get_all("Content-Length", [])) != 1:
                    return self._send(400)
                length = int(self.headers["Content-Length"])
                limit = {"/api/settings": 65536, "/api/favicon": 24576, "/api/backup": MAX_BACKUP_BYTES}.get(self.path, 10000)
                if not 0 <= length <= limit:
                    return self._send(413)
                raw = self.rfile.read(length)
                if not authorized:
                    return self._send(403)
                if len(raw) != length:
                    return self._send(400)
                body = json.loads(raw)
                if not isinstance(body, dict):
                    return self._send(400)
                if self.path == "/api/pause":
                    if type(body.get("paused")) is not bool:
                        return self._send(400)
                    tracker.set_paused(body["paused"])
                    return self._json({"paused": tracker.paused})
                if self.path == "/api/quit" and hasattr(self.server, "quit_app"):
                    if body != {"confirm": "QUIT"}:
                        return self._send(400)
                    self.server.quit_app()
                    return self._json({"quitting": True})
                if self.path == "/api/startup" and hasattr(self.server, "set_startup"):
                    if type(body.get("enabled")) is not bool:
                        return self._send(400)
                    return self._json({"startup": self.server.set_startup(body["enabled"])})
                if self.path == "/api/widget" and widget is not None:
                    if type(body.get("visible")) is not bool:
                        return self._send(400)
                    widget.set_visible(body["visible"])
                    return self._json({"visible": widget.visible})
                if self.path == "/api/favicon":
                    browser, domain = body["browser"], body["domain"]
                    if not isinstance(domain, str) or not isinstance(browser, str):
                        return self._send(400)
                    png = logos.decode_favicon(body["png"])
                    with tracker.state_lock:
                        report = reports.recent(browser)
                        if (not self._allow_icon(browser, domain) or not report or report[2] != domain
                                or report[4] or report[5]):
                            return self._send(403)
                        # Never persist an inactive/unmatched tab. Only the foreground
                        # tracking tick can commit a logo alongside its saved domain.
                        tracker.pending_icons[browser] = (domain, png)
                    return self._send(204)
                if self.path == "/api/tab":
                    private, audio = body.get("incognito", False), body.get("audible", False)
                    if type(private) is not bool or type(audio) is not bool:
                        return self._send(400)
                    is_test = body.get("test", False)
                    if type(is_test) is not bool:
                        return self._send(400)
                    browser = body.get("browser", "")
                    if browser != "" and browser not in BROWSERS:
                        return self._send(400)
                    title, domain = body["title"], body["domain"]
                    if not isinstance(title, str) or not isinstance(domain, str) or len(domain) > 253 or len(title) > 2048:
                        return self._send(400)
                    if is_test:
                        return self._send(204)
                    with tracker.state_lock:
                        pending = tracker.pending_icons.get(browser)
                        if pending and (private or pending[0] != domain):
                            del tracker.pending_icons[browser]
                        request_icon = (not private and self._allow_icon(browser, domain)
                                        and browser not in tracker.pending_icons and not store.has_favicon(domain))
                        if not tracker.paused:
                            reports.put(title.replace("\u200b", "").strip(), domain, audio, private,
                                        config.excluded(domain, tracker.cfg), browser)
                    return self._send(204, request_icon=request_icon)
                if self.path == "/api/settings":
                    patch = config.validate(body)
                    with tracker.state_lock:
                        config.update(tracker.cfg, **patch)
                        tracker.pruned = None
                        reports.clear()
                        tracker.pending_icons.clear()
                        tracker._stop("starting")
                    return self._json({"saved": True})
                if self.path == "/api/export":
                    kind = body.get("format")
                    if kind not in ("csv", "json"):
                        return self._send(400)
                    return self._export(kind)
                if self.path == "/api/widget-themes":
                    action = body["action"]
                    root = config.DATA_DIR
                    if action != "list":
                        key = body["id"]
                        if not widget_themes.valid_id(key):
                            return self._send(400)
                        pack = widget_themes.installed(root, key)
                        if action in ("download", "install"):
                            pack = pack or widget_themes.read(widget_themes.CATALOG, key)
                            if pack is None:
                                return self._send(404)
                            if action == "download":
                                return self._json(pack)
                            widget_themes.install(root, pack)
                        elif action == "apply" and (pack is not None or key in widget_themes.BUILT_IN):
                            opacity = pack["opacity"] if pack else .94
                            if widget is not None and hasattr(widget, "set_theme"):
                                widget.set_theme(key, opacity)
                            else:
                                config.update(tracker.cfg, widget_theme=key, widget_opacity=opacity)
                        else:
                            return self._send(400)
                    return self._json({"selected": tracker.cfg.get("widget_theme", "system"),
                                       "built_in": widget_themes.BUILT_IN, "packs": widget_themes.gallery(root)})
                if self.path == "/api/category":
                    kind, name, category = body["kind"], body["name"], body["category"]
                    if (kind not in ("app", "site") or not isinstance(name, str) or not 1 <= len(name) <= 2048
                            or (category is not None and category not in CATEGORIES)):
                        return self._send(400)
                    store.set_category(kind, name, category)
                    return self._json({"saved": True})
                if self.path == "/api/history":
                    action = body["action"]
                    if action == "timeline":
                        day, offset = date.fromisoformat(body["day"]), body.get("offset", 0)
                        if type(offset) is not int or not 0 <= offset <= 100000:
                            return self._send(400)
                        lo = datetime.combine(day, datetime.min.time()).timestamp()
                        hi = datetime.combine(day + timedelta(days=1), datetime.min.time()).timestamp()
                        rows, more = store.timeline(lo, hi, offset)
                        with tracker.state_lock:
                            domains = tracker.cfg.get("store_domains", True)
                        return self._json({"more": more, "sessions": [
                            {"id": row_id, "started": started, "start": start, "end": end, "app": app,
                             "site": site if domains and not estimated else ""}
                            for row_id, started, start, end, app, site, estimated in rows]})
                    if body.get("confirm") != "DELETE":
                        return self._send(400)
                    with tracker.state_lock:
                        if action == "delete-session" and type(body.get("id")) is int and body["id"] > 0:
                            if type(body.get("started")) not in (int, float):
                                return self._send(400)
                            if not store.delete_session(body["id"], body["started"]):
                                return self._send(404)
                        elif action == "delete-range":
                            first, last = date.fromisoformat(body["first"]), date.fromisoformat(body["last"])
                            if not first <= last <= datetime.fromtimestamp(tracker.clock()).date():
                                return self._send(400)
                            lo = datetime.combine(first, datetime.min.time()).timestamp()
                            hi = datetime.combine(last + timedelta(days=1), datetime.min.time()).timestamp()
                            store.delete_between(lo, hi)
                        else:
                            return self._send(400)
                        tracker.pending_icons.clear()
                        tracker.icon_attempts.clear()
                        tracker.reports.clear()
                        tracker._stop("paused" if tracker.paused else "starting")
                    return self._json({"deleted": True})
                if self.path == "/api/backup":
                    if body == {"action": "export"}:
                        backup = json.dumps(store.backup(), ensure_ascii=False, separators=(",", ":")).encode()
                        if len(backup) + 128 > MAX_BACKUP_BYTES:
                            return self._send(413)
                        return self._send(200, backup)
                    if body.get("action") == "restore" and body.get("confirm") == "REPLACE":
                        with tracker.state_lock:
                            store.restore_backup(body["backup"])
                            tracker.pending_icons.clear()
                            tracker.icon_attempts.clear()
                            tracker.reports.clear()
                            tracker._stop("paused" if tracker.paused else "starting")
                        return self._json({"restored": True})
                    return self._send(400)
                if self.path == "/api/delete":
                    if body.get("confirm") != "DELETE":
                        return self._send(400)
                    before = body["before"]
                    cutoff = float("inf") if before == "all" else datetime.combine(
                        date.fromisoformat(before), datetime.min.time()).timestamp()
                    if before != "all" and cutoff > tracker.clock():
                        return self._send(400)
                    with tracker.state_lock:
                        store.prune(cutoff)
                        tracker.pending_icons.clear()
                        tracker.icon_attempts.clear()
                        reports.clear()
                        tracker._stop("paused" if tracker.paused else "starting")
                    return self._json({"deleted": True})
            except (ValueError, KeyError, TypeError, OverflowError, RecursionError):
                return self._send(400)
            except (OSError, sqlite3.Error):
                return self._send(500)
            self._send(404)

    class Server(ThreadingHTTPServer):
        allow_reuse_address = False  # so a second copy cannot share the port on Windows
        daemon_threads = False

    server = Server(("127.0.0.1", port), Handler)
    return server
