"""Exercise a local server against synthetic 100,000-session history."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import http.client
import json
from pathlib import Path
import tempfile
import threading
import time

from wellbeing import config
from wellbeing.classify import TabReports
from wellbeing.server import make_server
from wellbeing.storage import Store, summary
from wellbeing.tracker import Tracker


def main():
    with tempfile.TemporaryDirectory() as tmp:
        store = Store(Path(tmp)/"load.db")
        with store.db:
            now = int(time.time())
            store.db.executemany(
                "INSERT INTO sessions(start,end,app,title,site,estimated) VALUES(?,?,?,?,?,0)",
                ((now-i*60, now-i*60+40, f"App {i%12}", f"Document {i}", "") for i in range(1,100001)))
        reports = TabReports()
        tracker = Tracker(store, None, reports, dict(config.DEFAULTS))
        server = make_server(0, store, tracker, reports)
        thread = threading.Thread(target=server.serve_forever)
        thread.start()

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
            return time.perf_counter()-started
        try:
            with ThreadPoolExecutor(max_workers=4) as pool:
                jobs = [pool.submit(request, i) for i in range(17)]
                writes = []
                for i in range(16):
                    started = time.perf_counter()
                    store.extend(1, now-19+i)
                    writes.append(time.perf_counter()-started)
                    time.sleep(.02)
                times = [job.result() for job in jobs]
            assert store.widget_summary()["total"] == summary(store, "today")["total"]
            assert store.db.execute("PRAGMA quick_check").fetchone() == ("ok",)
            print(f"100000 sessions, export {times[0]:.2f}s, slowest summary {max(times[1:]):.2f}s, slowest write {max(writes)*1000:.1f}ms")
        finally:
            server.shutdown()
            thread.join()
            server.server_close()
            store.db.close()


if __name__ == "__main__":
    main()
