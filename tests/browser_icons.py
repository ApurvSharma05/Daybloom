"""Optional MV3 integration test. Use a browser that supports --load-extension."""
import os
from io import BytesIO
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import shutil
import tempfile
import threading
import time

from PIL import Image
from playwright.sync_api import sync_playwright

from wellbeing import config
from wellbeing.server import make_server
from wellbeing.storage import Store
from wellbeing.tracker import Tracker
from wellbeing.classify import TabReports
from tests.test_app import FakeSystem


class SampleSite(BaseHTTPRequestHandler):
    def do_GET(self):
        is_icon = self.path == "/logo.png"
        self.send_response(200)
        self.send_header("Content-Type", "image/png" if is_icon else "text/html")
        self.end_headers()
        if is_icon:
            self.server.logo_requests += 1
            self.wfile.write(self.server.logo)
        else:
            self.wfile.write(b'<title>Sample</title><link rel="icon" href="/logo.png">Local demo')

    def log_message(self, *args):
        pass


def exercise(browser, tracker, site, origin, executable):
    page = browser.pages[0]
    page.goto(f"http://127.0.0.1:{site.server_port}/")
    for _ in range(30):
        page.wait_for_timeout(300)
        report = tracker.reports.recent()
        if report and report[2] == "127.0.0.1":
            tracker.system.window = (executable, "Sample", "Sample browser")
            tracker.tick()
            if tracker.store.has_favicon("127.0.0.1"):
                break
    assert tracker.store.has_favicon("127.0.0.1"), "Missing favicon. Check unpacked-extension support."
    with tracker.store.reader() as db:
        blob = db.execute("SELECT png FROM icons WHERE kind='site' AND name='127.0.0.1'").fetchone()[0]
    # Chromium can round semitransparent pixels while caching.
    with Image.open(BytesIO(site.logo)) as source, Image.open(BytesIO(blob)) as actual:
        assert source.size == actual.size
        a, b = source.convert("RGBA").tobytes(), actual.convert("RGBA").tobytes()
        assert sum(abs(x-y) for x, y in zip(a, b)) / len(a) < 2
    assert site.logo_requests == 1, "The browser should fetch the favicon only for the page itself"
    time.sleep(1.1)
    tracker.tick()
    worker = next(w for w in browser.service_workers if w.url.endswith("/background.js"))
    popup = browser.new_page()
    popup.goto(worker.url.replace("background.js", "popup.html"))
    popup.wait_for_selector("#rank-list img", timeout=4000)
    popup.close()
    page.goto(origin)
    page.wait_for_selector("#sites .badge img", timeout=4000)


def main():
    exe = Path(os.environ["WELLBEING_TEST_BROWSER"]).resolve(strict=True)
    with tempfile.TemporaryDirectory() as td, sync_playwright() as pw:
        root = Path(td)
        db = Store(root / "sample.db")
        tracker = Tracker(db, FakeSystem(), TabReports(), dict(config.DEFAULTS))
        server = make_server(0, db, tracker, tracker.reports)
        site = ThreadingHTTPServer(("127.0.0.1", 0), SampleSite)
        site.logo = Path("extension/icons/icon32.png").read_bytes()
        site.logo_requests = 0
        for listener in (server, site):
            threading.Thread(target=listener.serve_forever, daemon=True).start()
        try:
            # The test copy targets a disposable port, never an installed tracker's history.
            ext = shutil.copytree("extension", root / "ext")
            origin = f"http://127.0.0.1:{server.server_port}"
            for filename in ("background.js", "popup.js", "manifest.json"):
                path = ext / filename
                path.write_text(path.read_text(encoding="utf8").replace("http://127.0.0.1:8765", origin),
                                encoding="utf8")
            with pw.chromium.launch_persistent_context(
                    str(root / "browser"), executable_path=str(exe), headless=True,
                    args=["--disable-background-networking", f"--disable-extensions-except={ext}",
                          f"--load-extension={ext}"]) as browser:
                browser_name = "brave.exe" if "brave" in exe.name.lower() else "chrome.exe"
                exercise(browser, tracker, site, origin, browser_name)
            print("Unpacked extension, local favicon, popup and dashboard passed.")
        finally:
            for listener in (site, server):
                listener.shutdown()
                listener.server_close()
            db.db.close()


if __name__ == "__main__":
    main()
