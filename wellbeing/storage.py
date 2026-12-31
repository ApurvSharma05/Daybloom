"""SQLite session store and the aggregation behind the dashboard."""
import csv
import io
import json
import sqlite3
import threading
from collections import defaultdict
from contextlib import contextmanager, closing
from pathlib import Path
from datetime import datetime, time, timedelta

from . import config, logos

ICON_BUDGET = 20 * 1024 * 1024


class Store:
    def __init__(self, path):
        self.lock = threading.Lock()
        self._read_uri = None if str(path) == ":memory:" else Path(path).resolve().as_uri() + "?mode=ro"
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS sessions("
            "id INTEGER PRIMARY KEY, start REAL NOT NULL, end REAL NOT NULL,"
            "app TEXT NOT NULL, title TEXT NOT NULL, site TEXT NOT NULL,"
            "estimated INTEGER NOT NULL)")
        self.db.execute("CREATE INDEX IF NOT EXISTS ix_end ON sessions(end)")
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS icons("
            "kind TEXT NOT NULL, name TEXT NOT NULL, png BLOB NOT NULL, "
            "UNIQUE(kind, name))")
        self.db.commit()

    def save_icon(self, kind, name, png):
        # Only called from the tracking tick after saving the corresponding session.
        if not png or len(png) > logos.MAX_UPLOAD:
            return
        with self.lock, self.db:
            self.db.execute("INSERT OR REPLACE INTO icons VALUES(?,?,?)", (kind, name, png))
            size = self.db.execute("SELECT SUM(length(png)) FROM icons").fetchone()[0]
            if size > ICON_BUDGET:
                self.db.execute(
                    "DELETE FROM icons WHERE rowid IN (SELECT rowid FROM "
                    "(SELECT rowid, SUM(length(png)) OVER (ORDER BY rowid DESC) AS used "
                    "FROM icons) WHERE used > ?)", (ICON_BUDGET,))

    def has_favicon(self, domain):
        with self.lock:
            return self.db.execute("SELECT 1 FROM icons WHERE kind='site' AND name=?",
                                   (domain,)).fetchone() is not None

    def _remove_orphans(self):
        # Call in the same transaction as history deletion or idle correction.
        self.db.execute("DELETE FROM icons WHERE kind='app' AND name NOT IN (SELECT app FROM sessions)")
        self.db.execute("DELETE FROM icons WHERE kind='site' AND name NOT IN "
                        "(SELECT site FROM sessions WHERE site != '' AND estimated=0)")

    def add_logos(self, data, cfg):
        """Decorate only names present in a response, without exposing executable paths."""
        for kind in ("app", "site"):
            items = data.get(kind + "s", [])
            current = data.get("current_domain") if kind == "site" else None
            if current:
                items = [*items, {"name": current}]
            if kind == "site":
                if not cfg.get("store_domains", True):
                    continue
                items = [x for x in items if not x.get("estimated") and "." in x["name"]
                         and not config.excluded(x["name"], cfg)]
            if not items:
                continue
            names = [x["name"] for x in items]
            found = {}
            with self.reader() as db:
                for i in range(0, len(names), 400):
                    chunk = names[i:i+400]
                    marks = ",".join("?" for _ in chunk)
                    found.update(db.execute(
                        f"SELECT name,png FROM icons WHERE kind=? AND name IN ({marks})",
                        [kind, *chunk]))
            for item in items:
                name = item["name"]
                icon = logos.png_uri(found[name]) if name in found else logos.fallback(kind, name)
                if icon:
                    item["icon"] = icon
                    if current == name:
                        data["current_icon"] = icon


    def add(self, start, end, app, title, site, estimated):
        with self.lock, self.db:
            cur = self.db.execute(
                "INSERT INTO sessions(start,end,app,title,site,estimated) VALUES(?,?,?,?,?,?)",
                (start, end, app, title, site, int(estimated)))
            return cur.lastrowid

    def extend(self, row_id, end):
        with self.lock, self.db:
            self.db.execute("UPDATE sessions SET end=? WHERE id=?", (end, row_id))

    def trim_after(self, ts, first_row):
        """Never revise history preceding the current contiguous run."""
        with self.lock, self.db:
            self.db.execute("DELETE FROM sessions WHERE id>=? AND start>=?", (first_row, ts))
            self.db.execute("UPDATE sessions SET end=? WHERE id>=? AND end>?", (ts, first_row, ts))
            self._remove_orphans()

    def widget_summary(self, now=None):
        """Aggregate in SQL without reading titles, domains or prior days into Tk."""
        day = (now or datetime.now()).date()
        lo, hi = _midnight(day), _midnight(day + timedelta(days=1))
        with self.reader() as db:
            rows = db.execute(
                "SELECT app, SUM(min(end, ?) - max(start, ?)) AS elapsed "
                "FROM sessions WHERE end>? AND start<? AND end>start "
                "GROUP BY app ORDER BY elapsed DESC, min(id)", (hi, lo, lo, hi)).fetchall()
        return {"total": sum(seconds for _, seconds in rows),
                "apps": [{"name": app, "seconds": seconds} for app, seconds in rows]}

    def today_total(self):
        return self.widget_summary()["total"]

    def extension_summary(self, current_domain="", now=None):
        """Aggregate minimal today-only stats for the browser extension popup (no titles)."""
        day = (now or datetime.now()).date()
        lo, hi = _midnight(day), _midnight(day + timedelta(days=1))
        with self.reader() as db:
            app_rows = db.execute(
                "SELECT app, SUM(min(end, ?) - max(start, ?)) AS elapsed "
                "FROM sessions WHERE end>? AND start<? AND end>start "
                "GROUP BY app ORDER BY elapsed DESC, min(id)", (hi, lo, lo, hi)).fetchall()
            site_rows = db.execute(
                "SELECT site, SUM(min(end, ?) - max(start, ?)) AS elapsed, MAX(estimated) "
                "FROM sessions WHERE end>? AND start<? AND end>start AND site != '' "
                "GROUP BY site ORDER BY elapsed DESC, min(id)", (hi, lo, lo, hi)).fetchall()
        cur_seconds = 0.0
        if current_domain and current_domain != "Private browsing":
            for site, elapsed, _ in site_rows:
                if site == current_domain:
                    cur_seconds = elapsed
                    break
        return {
            "total": sum(seconds for _, seconds in app_rows),
            "apps_count": len(app_rows),
            "sites_count": len(site_rows),
            "apps": [{"name": app, "seconds": seconds} for app, seconds in app_rows[:3]],
            "sites": [{"name": site, "seconds": seconds, "estimated": bool(est)}
                      for site, seconds, est in site_rows[:3]],
            "current_domain_seconds": cur_seconds,
        }

    def prune(self, cutoff):
        with self.lock, self.db:
            self.db.execute("DELETE FROM sessions WHERE end<=?", (cutoff,))
            self.db.execute("UPDATE sessions SET start=? WHERE start<?", (cutoff, cutoff))
            self._remove_orphans()

    @contextmanager
    def reader(self):
        # A separate WAL reader holds a consistent snapshot without blocking ticks.
        if self._read_uri is None:
            with self.lock:
                yield self.db
        else:
            with closing(sqlite3.connect(self._read_uri, uri=True)) as db:
                yield db

    def export_chunks(self, kind):
        keys = ("start_unix", "end_unix", "app", "title", "site", "estimated")

        def safe(cell):
            if isinstance(cell, str) and cell.lstrip().startswith(("=", "+", "-", "@")):
                return "'" + cell
            return cell

        stream = io.StringIO(newline="")
        writer = csv.writer(stream)
        if kind == "csv":
            stream.write("\ufeff")
            writer.writerow(keys)
        elif kind == "json":
            stream.write("[")
        else:
            raise ValueError("Unsupported export format")
        with self.reader() as db:
            cursor = db.execute("SELECT start,end,app,title,site,estimated FROM sessions ORDER BY start,id")
            for i, row in enumerate(cursor):
                if kind == "csv":
                    writer.writerow([safe(x) for x in row])
                else:
                    if i:
                        stream.write(",")
                    stream.write(json.dumps(dict(zip(keys, row))))
                if stream.tell() >= 65536:
                    yield stream.getvalue().encode()
                    stream.seek(0)
                    stream.truncate()
        if kind == "json":
            stream.write("]")
        if stream.tell():
            yield stream.getvalue().encode()

    def export(self, kind):
        return b"".join(self.export_chunks(kind))

    def between(self, start, end):
        with self.reader() as db:
            return db.execute(
                "SELECT start,end,app,title,site,estimated FROM sessions "
                "WHERE end>? AND start<?", (start, end)).fetchall()


def range_days(name, today):
    if name == "yesterday":
        return [today - timedelta(days=1)]
    if name == "week":
        return [today - timedelta(days=i) for i in range(6, -1, -1)]
    return [today]


def _midnight(day):
    return datetime.combine(day, time()).timestamp()


def _top(totals, limit=None):
    items = sorted(totals.items(), key=lambda kv: -kv[1])
    return items[:limit]


def summary(store, name, now=None):
    now = now or datetime.now()
    days = range_days(name, now.date())
    lo, hi = _midnight(days[0]), _midnight(days[-1] + timedelta(days=1))

    apps, sites = defaultdict(float), defaultdict(float)
    app_titles = defaultdict(lambda: defaultdict(float))
    site_titles = defaultdict(lambda: defaultdict(float))
    estimated = set()
    hours = [defaultdict(float) for _ in range(24)]
    site_hours = defaultdict(lambda: [0] * 24)
    per_day = {d.isoformat(): 0.0 for d in days}
    per_day_apps = {d.isoformat(): defaultdict(float) for d in days}

    for start, end, app, title, site, est in store.between(lo, hi):
        t, end = max(start, lo), min(end, hi)
        if end <= t:
            continue
        seconds = end - t
        apps[app] += seconds
        if title:
            app_titles[app][title] += seconds
        if site:
            sites[site] += seconds
            if est:
                estimated.add(site)
            if title:
                site_titles[site][title] += seconds
        while t < end:  # split across clock hours and days
            local = datetime.fromtimestamp(t)
            boundary = (local.replace(minute=0, second=0, microsecond=0)
                        + timedelta(hours=1)).timestamp()
            piece = min(end, boundary) - t
            if piece <= 0:
                piece = end - t
            day_key = local.date().isoformat()
            hours[local.hour][app] += piece
            if site:
                site_hours[site][local.hour] += piece
            per_day[day_key] += piece
            per_day_apps[day_key][app] += piece
            t += piece

    return {
        "range": name,
        "from": days[0].isoformat(),
        "to": days[-1].isoformat(),
        "total": sum(apps.values()),
        "apps": [{"name": n, "seconds": s, "titles": _top(app_titles[n], 15)}
                 for n, s in _top(apps)],
        "sites": [{"name": n, "seconds": s, "estimated": n in estimated,
                   "titles": _top(site_titles[n], 15), "hours": site_hours[n]} for n, s in _top(sites)],
        "hours": [dict(h) for h in hours],
        "days": [{"date": d, "seconds": s, "apps": _top(per_day_apps[d], 15)}
                 for d, s in per_day.items()],
    }
