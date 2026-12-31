"""Tests for civil-day bucketing and the bounded GET /api/calendar endpoint."""
import json
import threading
import unittest
import urllib.error
import urllib.request
from datetime import date, datetime
from unittest.mock import patch

from tests.test_app import Base
from wellbeing.server import make_server
from wellbeing.storage import bucket_by_day, calendar_totals, summary


class CalendarStorageTests(Base):
    def test_midnight_acceptance_fixture_and_deletions(self):
        # 23:50 on May 20 through 00:20 on May 21 -> 10m and 20m.
        start = datetime(2026, 5, 20, 23, 50).timestamp()
        end = datetime(2026, 5, 21, 0, 20).timestamp()
        row1 = self.store.add(start, end, "VS Code", "SECRET_DOC", "github.com", False)
        now = datetime(2026, 5, 21, 12, 0)
        res = calendar_totals(self.store, date(2026, 5, 19), date(2026, 5, 22), now=now)
        self.assertEqual(res["today"], "2026-05-21")
        self.assertEqual(
            res["days"],
            [
                {"date": "2026-05-19", "seconds": None},
                {"date": "2026-05-20", "seconds": 600.0},
                {"date": "2026-05-21", "seconds": 1200.0},
                {"date": "2026-05-22", "seconds": None},
            ],
        )

        # Add 40 minutes to May 21 -> 3600s (1 hour threshold).
        extra_start = datetime(2026, 5, 21, 9, 0).timestamp()
        row2 = self.store.add(extra_start, extra_start + 2400, "Brave", "", "", False)
        res2 = calendar_totals(self.store, date(2026, 5, 20), date(2026, 5, 21), now=now)
        self.assertEqual([d["seconds"] for d in res2["days"]], [600.0, 3600.0])

        # Delete the extra session -> May 21 drops back to 1200s.
        self.assertTrue(self.store.delete_session(row2, extra_start))
        res3 = calendar_totals(self.store, date(2026, 5, 20), date(2026, 5, 21), now=now)
        self.assertEqual([d["seconds"] for d in res3["days"]], [600.0, 1200.0])

        # Delete the spanning session -> both days become null (absent evidence).
        self.assertTrue(self.store.delete_session(row1, start))
        res4 = calendar_totals(self.store, date(2026, 5, 20), date(2026, 5, 21), now=now)
        self.assertEqual([d["seconds"] for d in res4["days"]], [None, None])

    def test_calendar_matches_summary_totals_across_leap_and_year_boundaries(self):
        # Include leap day 2028-02-29, year boundary 2026-12-31 -> 2027-01-01, and a 54-column year (2000).
        for dt_start, secs in [
            (datetime(2026, 12, 31, 23, 30), 3600),
            (datetime(2028, 2, 28, 23, 45), 1800),
            (datetime(2028, 2, 29, 14, 0), 5400),
            (datetime(2028, 3, 1, 9, 0), 900),
        ]:
            self.store.add(dt_start.timestamp(), dt_start.timestamp() + secs, "Word", "", "", False)

        now_ny = datetime(2027, 1, 2, 12)
        week_sum = summary(self.store, "week", now_ny)
        cal_ny = calendar_totals(
            self.store, date.fromisoformat(week_sum["from"]), date.fromisoformat(week_sum["to"]), now=now_ny
        )
        for sd, cd in zip(week_sum["days"], cal_ny["days"]):
            self.assertEqual(sd["date"], cd["date"])
            self.assertAlmostEqual(sd["seconds"], cd["seconds"] or 0.0, places=2)

        cal_leap = calendar_totals(self.store, date(2028, 2, 28), date(2028, 3, 1), now=datetime(2028, 3, 2, 9))
        self.assertEqual(
            cal_leap["days"],
            [
                {"date": "2028-02-28", "seconds": 900.0},
                {"date": "2028-02-29", "seconds": 6300.0},
                {"date": "2028-03-01", "seconds": 900.0},
            ],
        )

        # Year 2000 is a leap year with 366 days (54 week columns when Sunday-first).
        cal_2000 = calendar_totals(self.store, date(2000, 1, 1), date(2000, 12, 31), now=datetime(2026, 5, 21))
        self.assertEqual(len(cal_2000["days"]), 366)
        self.assertEqual(cal_2000["days"][0]["date"], "2000-01-01")
        self.assertEqual(cal_2000["days"][-1]["date"], "2000-12-31")

    def test_session_ending_exactly_at_midnight_does_not_mark_next_day(self):
        start = datetime(2026, 5, 20, 23, 50).timestamp()
        end = datetime(2026, 5, 21, 0, 0).timestamp()
        buckets = bucket_by_day([(start, end)], date(2026, 5, 20), date(2026, 5, 21))
        self.assertEqual(buckets, {"2026-05-20": 600.0})

    def test_restore_and_prune_reflect_in_calendar(self):
        t = datetime(2026, 5, 18, 10, 0).timestamp()
        self.store.add(t, t + 1200, "Notion", "", "", False)
        backup = json.loads(json.dumps(self.store.backup()))
        self.store.prune(datetime(2026, 5, 19, 0, 0).timestamp())
        now = datetime(2026, 5, 21, 12)
        self.assertIsNone(calendar_totals(self.store, date(2026, 5, 18), date(2026, 5, 18), now)["days"][0]["seconds"])
        self.store.restore_backup(backup)
        self.assertEqual(calendar_totals(self.store, date(2026, 5, 18), date(2026, 5, 18), now)["days"][0]["seconds"], 1200.0)


class CalendarHttpTests(Base):
    def setUp(self):
        super().setUp()
        self.server = make_server(0, self.store, self.tracker, self.reports)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        super().tearDown()

    def get(self, path, headers=None):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", headers=headers or {})
        try:
            with self.opener.open(req) as res:
                return res.status, json.loads(res.read())
        except urllib.error.HTTPError as err:
            with err:
                return err.code, None

    def test_calendar_validation_privacy_and_host_protection(self):
        now = datetime(2026, 5, 21, 12)
        t = datetime(2026, 5, 21, 9).timestamp()
        self.store.add(t, t + 1800, "PrivateApp", "SECRET_TITLE", "secret.example", False)

        # Reject invalid Host header
        self.assertEqual(self.get("/api/calendar?from=2026-05-01&to=2026-05-21", {"Host": "evil.example"})[0], 403)
        # Reject missing, malformed, reversed, duplicate, and >366 day spans
        for bad in (
            "/api/calendar",
            "/api/calendar?from=2026-05-01",
            "/api/calendar?to=2026-05-01",
            "/api/calendar?from=2026-5-1&to=2026-05-02",
            "/api/calendar?from=2026-02-29&to=2026-03-01",
            "/api/calendar?from=2026-05-10&to=2026-05-01",
            "/api/calendar?from=2025-01-01&to=2026-01-02",  # 367 days
            "/api/calendar?from=2026-05-01&from=2026-05-02&to=2026-05-03",
        ):
            self.assertEqual(self.get(bad)[0], 400, bad)

        with patch("wellbeing.server.calendar_totals", wraps=lambda s, a, b: calendar_totals(s, a, b, now=now)):
            # 366-day leap year span is allowed
            code, body = self.get("/api/calendar?from=2028-01-01&to=2028-12-31")
            self.assertEqual(code, 200)
            self.assertEqual(len(body["days"]), 366)

            code, body = self.get("/api/calendar?from=2026-05-20&to=2026-05-22")
            self.assertEqual(code, 200)
            self.assertEqual(set(body.keys()), {"today", "from", "to", "days"})
            self.assertEqual(body["today"], "2026-05-21")
            self.assertEqual(body["days"][0], {"date": "2026-05-20", "seconds": None})
            self.assertEqual(body["days"][1], {"date": "2026-05-21", "seconds": 1800.0})
            self.assertEqual(body["days"][2], {"date": "2026-05-22", "seconds": None})
            serialized = json.dumps(body)
            for forbidden in ("PrivateApp", "SECRET_TITLE", "secret.example"):
                self.assertNotIn(forbidden, serialized)


if __name__ == "__main__":
    unittest.main()
