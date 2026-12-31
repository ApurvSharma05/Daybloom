"""Exercise the tray callback, Tk and socket with temporary data and no activity capture."""
import logging
import socket
import threading
import sys
import tempfile
import tkinter
import urllib.request
from pathlib import Path
from unittest.mock import patch

import pystray
from wellbeing import __main__ as app, config, winapi

def main():
    class TestIcon:
        def __init__(self, name, image, title, menu):
            self.title, self.menu = title, menu

        def run(self, setup):
            self.worker = threading.Thread(target=setup, args=(self,))
            self.worker.start()

        def update_menu(self):
            pass

        def stop(self):
            self.worker.join(timeout=3)

    factory = pystray.Icon if "--native-tray" in sys.argv else TestIcon
    tk = tkinter.Tk
    icons = []
    checked = []
    def create_icon(*args):
        icons.append(factory(*args))
        return icons[-1]

    def verify():
        try:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open(f"http://127.0.0.1:{port}/api/summary", timeout=2) as res:
                checked.append((res.status, icons[-1].title))
            if len(checked) == 2:
                origin = f"http://127.0.0.1:{port}"
                request = urllib.request.Request(origin + "/api/quit", b'{"confirm":"QUIT"}',
                    {"Origin": origin, "X-Wellbeing": "1", "Content-Type": "application/json"})
                with opener.open(request, timeout=2) as res:
                    assert res.status == 200 and b"quitting" in res.read()
                return
        except Exception:
            checked.clear()
            raise
        finally:
            if len(checked) != 2:
                icons[-1].menu.items[-1](icons[-1])

    def create_root():
        root = tk()
        root.after(1500, verify)
        return root

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]

    with tempfile.TemporaryDirectory() as tmp, patch.object(
        pystray, "Icon", create_icon), patch.object(tkinter, "Tk", create_root), patch.object(
        winapi, "foreground", return_value=None), patch.object(config, "load", return_value=dict(
            config.DEFAULTS, port=port, show_widget=False)), patch.multiple(
            config, DB_PATH=Path(tmp)/"test.db", LOG_PATH=Path(tmp)/"test.log"), patch.object(
            sys, "argv", ["run.pyw", "--silent"]):
        try:
            for i in range(2):
                app.main()
                assert len(checked) == i + 1
                assert checked[-1][0] == 200 and checked[-1][1].startswith("Today:"), checked
                print(("Tray" if i == 0 else "Dashboard"), "quit and HTTP cycle", i+1, "passed")
        finally:
            logging.shutdown()

if __name__ == "__main__":
    main()
