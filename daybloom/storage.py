"""SQLite session store and the aggregation behind the dashboard."""
import csv
import io
import json
import math
import sqlite3
import threading
from collections import defaultdict
from contextlib import contextmanager, closing
from pathlib import Path
from datetime import datetime, time, timedelta

from . import config, logos
from .categories import CATEGORIES, category_for, session_category

ICON_BUDGET = 20 * 1024 * 1024
MAX_BACKUP_BYTES = 32 * 1024 * 1024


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
        self.db.execute("CREATE TABLE IF NOT EXISTS categories (kind TEXT, name TEXT, category TEXT NOT NULL, "
                        "PRIMARY KEY(kind, name))")
        self.db.commit()

    def category_overrides(self):
        with self.reader() as db:
            return {(kind, name): category for kind, name, category in db.execute("SELECT kind,name,category FROM categories")}

    def set_category(self, kind, name, category):
        with self.lock, self.db:
            if category is None:
                self.db.execute("DELETE FROM categories WHERE kind=? AND name=?", (kind, name))
            else:
                self.db.execute("INSERT OR REPLACE INTO categories VALUES(?,?,?)", (kind, name, category))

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
                if kind == "app" and name.casefold() in ("whatsapp.root", "whatsapp", "whatsapp desktop"):
                    icon = logos.fallback(kind, name) or (logos.png_uri(found[name]) if name in found else None)
                else:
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
            self._remove_unused_categories()

    def _remove_unused_categories(self):
        self.db.execute("DELETE FROM categories WHERE kind='app' AND name NOT IN (SELECT app FROM sessions)")
        self.db.execute("DELETE FROM categories WHERE kind='site' AND name NOT IN (SELECT site FROM sessions)")

    def timeline(self, start, end, offset, limit=50):
        with self.reader() as db:
            rows = db.execute("SELECT id, start, max(start,?), min(end,?), app, site, estimated FROM sessions "
                              "WHERE end>? AND start<? AND end>start ORDER BY start DESC,id DESC LIMIT ? OFFSET ?",
                              (start, end, start, end, limit + 1, offset)).fetchall()
        return rows[:limit], len(rows) > limit

    def delete_session(self, row_id, started):
        with self.lock, self.db:
            deleted = self.db.execute("DELETE FROM sessions WHERE id=? AND start=?", (row_id, started)).rowcount
            if deleted:
                self._remove_orphans()
                self._remove_unused_categories()
            return bool(deleted)

    def delete_between(self, lo, hi):
        with self.lock, self.db:
            # For a session spanning both bounds, save its later portion before trimming the original.
            self.db.execute("INSERT INTO sessions(start,end,app,title,site,estimated) "
                            "SELECT ?,end,app,title,site,estimated FROM sessions WHERE start<? AND end>?", (hi, lo, hi))
            self.db.execute("DELETE FROM sessions WHERE start>=? AND start<? AND end<=?", (lo, hi, hi))
            self.db.execute("UPDATE sessions SET end=? WHERE start<? AND end>?", (lo, lo, lo))
            self.db.execute("UPDATE sessions SET start=? WHERE start>=? AND start<? AND end>?", (hi, lo, hi, hi))
            self._remove_orphans()
            self._remove_unused_categories()

    def backup(self):
        with self.reader() as db, db:
            db.execute("BEGIN")
            sessions = db.execute("SELECT start,end,app,title,site,estimated FROM sessions ORDER BY start,id").fetchall()
            categories = db.execute("SELECT kind,name,category FROM categories ORDER BY kind,name").fetchall()
        return {"type": "daybloom-history-backup", "version": 1, "sessions": sessions, "categories": categories}

    def restore_backup(self, backup):
        if (not isinstance(backup, dict) or backup.get("version") != 1
                or backup.get("type") not in ("daybloom-history-backup", "wellbeing-history-backup")):
            raise ValueError("Unrecognized backup")
        sessions, categories = backup["sessions"], backup["categories"]
        if not isinstance(sessions, list) or not isinstance(categories, list):
            raise ValueError("Invalid backup rows")
        upper = (datetime.now() + timedelta(days=1)).timestamp()
        for row in sessions:
            if not isinstance(row, list) or len(row) != 6:
                raise ValueError("Invalid activity record")
            start, end, app, title, site, estimated = row
            if (any(type(number) not in (int, float) or not math.isfinite(number) for number in (start, end))
                    or not 0 <= start <= end <= upper or type(estimated) is not int or estimated not in (0, 1)
                    or any(not isinstance(value, str) or len(value) > 2048 for value in (app, title, site))
                    or not app.strip()):
                raise ValueError("Invalid activity record")
        for row in categories:
            if (not isinstance(row, list) or len(row) != 3 or row[0] not in ("app", "site")
                    or not isinstance(row[1], str) or not 1 <= len(row[1]) <= 2048 or row[2] not in CATEGORIES):
                raise ValueError("Invalid category record")
        with self.lock, self.db:
            self.db.execute("DELETE FROM sessions")
            self.db.execute("DELETE FROM categories")
            self.db.execute("DELETE FROM icons")
            self.db.executemany("INSERT INTO sessions(start,end,app,title,site,estimated) VALUES(?,?,?,?,?,?)", sessions)
            self.db.executemany("INSERT INTO categories VALUES(?,?,?)", categories)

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

    def session_spans(self, start, end):
        """Read only (start, end) pairs intersecting [start, end) for calendar totals."""
        with self.reader() as db:
            return db.execute(
                "SELECT start,end FROM sessions "
                "WHERE end>? AND start<? AND end>start", (start, end)).fetchall()


def range_days(name, today):
    if name == "yesterday":
        return [today - timedelta(days=1)]
    if name == "week":
        return [today - timedelta(days=i) for i in range(6, -1, -1)]
    if name == "month":
        first = today.replace(day=1)
        return [first + timedelta(days=i) for i in range(today.day)]
    return [today]


def _midnight(day):
    return datetime.combine(day, time()).timestamp()


def bucket_by_day(rows, first_day, last_day):
    """Clip (start, end) spans to [first_day, last_day] across consecutive local midnights."""
    totals = {}
    lo = _midnight(first_day)
    hi = _midnight(last_day + timedelta(days=1))
    for start, end in rows:
        t = max(start, lo)
        stop = min(end, hi)
        if stop <= t:
            continue
        day = datetime.fromtimestamp(t).date()
        if day < first_day:
            day = first_day
        while t < stop and day <= last_day:
            boundary = _midnight(day + timedelta(days=1))
            if boundary <= t:
                day += timedelta(days=1)
                continue
            piece = min(stop, boundary) - t
            if piece > 0:
                key = day.isoformat()
                totals[key] = totals.get(key, 0.0) + piece
            t = min(stop, boundary)
            day += timedelta(days=1)
    return totals


def calendar_totals(store, first_day, last_day, now=None):
    """Return bounded daily totals only; null marks dates without recorded evidence."""
    today = (now or datetime.now()).date()
    lo = _midnight(first_day)
    hi = _midnight(last_day + timedelta(days=1))
    totals = bucket_by_day(store.session_spans(lo, hi), first_day, min(last_day, today)) if first_day <= today else {}
    days = []
    cur = first_day
    while cur <= last_day:
        key = cur.isoformat()
        val = totals.get(key) if cur <= today else None
        days.append({"date": key, "seconds": round(val, 3) if val and val > 0 else None})
        cur += timedelta(days=1)
    return {
        "today": today.isoformat(),
        "from": first_day.isoformat(),
        "to": last_day.isoformat(),
        "days": days,
    }


def _top(totals, limit=None):
    items = sorted(totals.items(), key=lambda kv: -kv[1])
    return items[:limit]


def summary(store, name, now=None):
    now = now or datetime.now()
    days = range_days(name, now.date())
    first = days[0]
    overrides = store.category_overrides()
    if name not in ("week", "month"):
        end = _midnight(days[-1] + timedelta(days=1))
        prev_day = first - timedelta(days=1)
        prev_lo = _midnight(prev_day)
        rows = store.between(prev_lo, end)
        result = _summarize(rows, name, days, end, overrides)
        result["today"] = now.date().isoformat()
        # Compare today against yesterday through the same local clock time,
        # and yesterday against the preceding full day.
        if name == "today":
            prev_hi = datetime.combine(prev_day, now.time()).timestamp()
            cur_matched_hi = now.timestamp()
            matched = _summarize(rows, name, days, cur_matched_hi)
        else:
            prev_hi = _midnight(first)
            matched = result
        previous = _summarize(rows, name, [prev_day], prev_hi)
        result["comparison"] = {
            "from": prev_day.isoformat(), "to": prev_day.isoformat(), "current_to": first.isoformat(),
            "total": previous["total"], "current_total": matched["total"],
            "days": [{"date": d["date"], "seconds": d["seconds"]} for d in previous["days"]],
        }
        if name == "today":
            result["comparison"]["cutoff_time"] = now.strftime("%H:%M")
        return result

    previous_first = (first - timedelta(days=1)).replace(day=1) if name == "month" else first - timedelta(days=7)
    matched_count = min(len(days), (first - previous_first).days)
    previous_days = [previous_first + timedelta(days=i) for i in range(matched_count)]
    end = now.timestamp()
    rows = store.between(_midnight(previous_first), end)
    result = _summarize(rows, name, days, end, overrides)
    result["today"] = now.date().isoformat()

    # Pair calendar days through the same local time and omit unmatched days from deltas.
    if matched_count == len(days):
        previous_end = datetime.combine(previous_days[-1], now.time()).timestamp()
        matched = result
    else:
        previous_end = _midnight(first)
        matched = _summarize(rows, name, days[:matched_count], _midnight(days[matched_count]))
    previous = _summarize(rows, name, previous_days, previous_end)
    result["comparison"] = {
        "from": previous["from"], "to": previous["to"], "current_to": matched["to"],
        "total": previous["total"], "current_total": matched["total"],
        "days": [{"date": d["date"], "seconds": d["seconds"]} for d in previous["days"]],
    }
    if previous["total"]:
        for key in ("apps", "sites"):
            current_seconds = {item["name"]: item["seconds"] for item in matched[key]}
            previous_seconds = {item["name"]: item["seconds"] for item in previous[key]}
            for item in result[key]:
                label = item["name"]
                item["change_seconds"] = current_seconds.get(label, 0) - previous_seconds.get(label, 0)
    return result


def _summarize(rows, name, days, hi, overrides=None):
    lo = _midnight(days[0])

    apps, sites = defaultdict(float), defaultdict(float)
    app_titles = defaultdict(lambda: defaultdict(float))
    site_titles = defaultdict(lambda: defaultdict(float))
    estimated = set()
    hours = [defaultdict(float) for _ in range(24)]
    site_hours = defaultdict(lambda: [0] * 24)
    per_day = {d.isoformat(): 0.0 for d in days}
    per_day_apps = {d.isoformat(): defaultdict(float) for d in days}
    category_totals = defaultdict(float)
    category_cache = {}

    for start, end, app, title, site, est in rows:
        t, end = max(start, lo), min(end, hi)
        if end <= t:
            continue
        seconds = end - t
        apps[app] += seconds
        if overrides is not None:
            key = (app, site, est)
            if key not in category_cache:
                category_cache[key] = session_category(app, site, est, overrides)
            category_totals[category_cache[key]] += seconds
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
            if boundary <= t:
                # Guard against ambiguous repeated local hours during DST fall-back.
                boundary = min(end, t + 3600.0)
            piece = min(end, boundary) - t
            if piece <= 0:
                break
            day_key = local.date().isoformat()
            hours[local.hour][app] += piece
            if site:
                site_hours[site][local.hour] += piece
            if day_key in per_day:
                per_day[day_key] += piece
                per_day_apps[day_key][app] += piece
            t += piece

    result = {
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
    if overrides is not None:
        result["categories"] = _top(category_totals)
        for kind in ("app", "site"):
            for item in result[kind + "s"]:
                item["category"] = category_for(kind, item["name"], overrides) or "Other"
                item["category_overridden"] = (kind, item["name"]) in overrides
    return result
