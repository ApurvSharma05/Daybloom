"""Exercise a local server against synthetic 100,000-session history."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date, timedelta
import http.client
import json
from pathlib import Path
import platform
import tempfile
import threading
import time

from wellbeing import config
from wellbeing.classify import TabReports
from wellbeing.server import make_server
from wellbeing.storage import Store, summary
from wellbeing.tracker import Tracker


def _pct(values, q):
    s = sorted(values)
    idx = min(len(s) - 1, max(0, int(round((len(s) - 1) * q))))
    return s[idx]


def main():
    with tempfile.TemporaryDirectory() as tmp:
        store = Store(Path(tmp) / "load.db")
        with store.db:
            now = int(time.time())
            store.db.executemany(
                "INSERT INTO sessions(start,end,app,title,site,estimated) VALUES(?,?,?,?,?,0)",
                ((now - i * 60, now - i * 60 + 40, f"App {i % 12}", f"Document {i}", "") for i in range(1, 100001)),
            )
        reports = TabReports()
        tracker = Tracker(store, None, reports, dict(config.DEFAULTS))
        server = make_server(0, store, tracker, reports)
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        today = date.today()
        d30 = today - timedelta(days=29)
        d365 = today - timedelta(days=364)

        def get_calendar(first, last):
            started = time.perf_counter()
            with closing(http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=15)) as conn:
                conn.request("GET", f"/api/calendar?from={first.isoformat()}&to={last.isoformat()}")
                response = conn.getresponse()
                assert response.status == 200, response.status
                body = json.load(response)
                assert len(body["days"]) == (last - first).days + 1
            return (time.perf_counter() - started) * 1000.0

        def request(i):
            started = time.perf_counter()
            with closing(http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=15)) as conn:
                if i == 0:
                    conn.request("POST", "/api/export", b'{"format":"csv"}', {
                        "Origin": f"http://127.0.0.1:{server.server_port}", "X-Wellbeing": "1"})
                else:
                    name = ("today", "week", "month")[i % 3]
                    conn.request("GET", "/api/summary?range=" + name)
                response = conn.getresponse()
                assert response.status == 200, response.status
                if i == 0:
                    assert sum(block.count(b"\n") for block in iter(lambda: response.read(65536), b"")) == 100001
                else:
                    data = json.load(response)
                    assert data["range"] == name and data["total"] > 0
                    if name == "month":
                        assert data["comparison"]["days"]
            return time.perf_counter() - started

        try:
            cold_30 = get_calendar(d30, today)
            cold_yr = get_calendar(d365, today)
            warm_30 = [get_calendar(d30, today) for _ in range(30)]
            warm_yr = [get_calendar(d365, today) for _ in range(30)]

            with ThreadPoolExecutor(max_workers=4) as pool:
                jobs = [pool.submit(request, i) for i in range(17)]
                writes = []
                for i in range(16):
                    started = time.perf_counter()
                    store.extend(1, now - 19 + i)
                    writes.append((time.perf_counter() - started) * 1000.0)
                    time.sleep(.02)
                times = [job.result() for job in jobs]

            # Concurrent write latency while annual calendar reads run
            with ThreadPoolExecutor(max_workers=2) as pool:
                yr_jobs = [pool.submit(get_calendar, d365, today) for _ in range(10)]
                conc_writes = []
                for i in range(10):
                    started = time.perf_counter()
                    store.extend(1, now - 10 + i)
                    conc_writes.append((time.perf_counter() - started) * 1000.0)
                    time.sleep(.01)
                for j in yr_jobs:
                    j.result()

            assert store.widget_summary()["total"] == summary(store, "today")["total"]
            assert store.db.execute("PRAGMA quick_check").fetchone() == ("ok",)
            print(f"Machine: {platform.platform()} | Python {platform.python_version()}")
            print(f"100000 sessions | export {times[0]:.2f}s | slowest summary {max(times[1:]):.2f}s")
            print(f"30d calendar: cold {cold_30:.1f}ms | warm p50 {_pct(warm_30, .5):.1f}ms | p95 {_pct(warm_30, .95):.1f}ms | max {max(warm_30):.1f}ms")
            print(f"1yr calendar: cold {cold_yr:.1f}ms | warm p50 {_pct(warm_yr, .5):.1f}ms | p95 {_pct(warm_yr, .95):.1f}ms | max {max(warm_yr):.1f}ms")
            print(f"Writes (mixed): p95 {_pct(writes, .95):.1f}ms | max {max(writes):.1f}ms | (during 1yr reads): p95 {_pct(conc_writes, .95):.1f}ms | max {max(conc_writes):.1f}ms")
        finally:
            server.shutdown()
            thread.join()
            server.server_close()
            store.db.close()


if __name__ == "__main__":
    main()
