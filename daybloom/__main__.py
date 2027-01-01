"""Tray application entry point: python -m daybloom"""
import logging
import os
import sys
import threading
import webbrowser
import http.client
import json
from logging.handlers import RotatingFileHandler
from pathlib import Path

from . import PRODUCT_NAME, config
from .classify import TabReports
from .server import make_server
from .storage import Store
from .tracker import Tracker
from .widget import DesktopWidget, fmt_duration


def icon_image(paused, seconds=0):
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    colors = ["#9c9c9c"] * 3 if paused else ["#257de0", "#f47230", "#00b894"]
    for color, start, end in zip(colors, (-90, 90, 200), (90, 200, 270)):
        draw.arc((6, 6, 58, 58), start, end, fill=color, width=12)
    if seconds and not paused:
        draw.arc((16, 16, 48, 48), -90, -90 + min(360, seconds / 240), fill="#257de0", width=6)
    return img


def autostart_command():
    launcher_exe = getattr(sys, "daybloom_exe", None)
    if launcher_exe:
        return f'"{launcher_exe}" --silent'
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    launcher = Path(__file__).resolve().parent.parent / "run.pyw"
    return f'"{pythonw}" "{launcher}" --silent'


def register_startup(winapi, enabled=True):
    command = autostart_command() if enabled else None
    winapi.set_autostart(command)
    if winapi.autostart_command_value() != command:
        raise OSError("Windows did not save the startup entry")


def existing_tracker(port):
    """Do not open an unrelated application when the loopback port is busy."""
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=1.5)
    try:
        conn.request("GET", "/api/health")
        res = conn.getresponse()
        if res.status != 200:
            return False
        data = json.loads(res.read(1024))
        return isinstance(data, dict) and data.get("app") in ("daybloom", "wellbeing")
    except (OSError, ValueError, http.client.HTTPException):
        return False
    finally:
        conn.close()


def main():
    if sys.platform != "win32":
        sys.exit("This tracker runs on Windows only.")
    import pystray
    from . import winapi

    if "--enable-startup" in sys.argv:
        register_startup(winapi)
        config.update(config.load(), startup_configured=True)
        print("Start with Windows enabled and verified.")
        return
    cfg = config.load()
    if "--no-widget" in sys.argv:
        cfg["show_widget"] = False

    logging.basicConfig(handlers=[RotatingFileHandler(config.LOG_PATH, maxBytes=524288, backupCount=2, delay=True)],
                        level=logging.WARNING,
                        format="%(asctime)s %(levelname)s %(message)s")
    url = f"http://127.0.0.1:{cfg['port']}/"
    store = Store(config.DB_PATH)
    reports = TabReports()
    tracker = Tracker(store, winapi, reports, cfg)

    def fetch_widget_summary():
        data = store.widget_summary()
        data["apps"] = data["apps"][:3]
        store.add_logos(data, cfg)
        with tracker.state_lock:
            status = tracker.status
            paused = tracker.paused
            current_app = tracker.current_app if (not paused and status == "active") else ""
        data["status"] = status
        data["paused"] = paused
        data["current_app"] = current_app
        if current_app:
            matched = next((a.get("icon") for a in data["apps"] if a["name"] == current_app), None)
            if matched:
                data["current_app_icon"] = matched
            else:
                tmp = {"apps": [{"name": current_app}]}
                store.add_logos(tmp, cfg)
                if tmp["apps"][0].get("icon"):
                    data["current_app_icon"] = tmp["apps"][0]["icon"]
        return data

    def set_paused(val):
        tracker.set_paused(bool(val))

    widget = DesktopWidget(
        cfg=cfg,
        fetch_summary=fetch_widget_summary,
        set_paused=set_paused,
        url=url,
    )

    try:
        server = make_server(cfg["port"], store, tracker, reports, widget=widget)
    except OSError:
        store.db.close()
        if not existing_tracker(cfg["port"]):
            logging.error("Local service unavailable on port %s", cfg["port"])
            raise RuntimeError("Port unavailable. Quit any earlier tracker before starting this version.")
        if "--silent" not in sys.argv:
            webbrowser.open(url)
        return

    migrate = (getattr(sys, "daybloom_exe", None) and winapi.autostart_enabled()
               and winapi.autostart_command_value() != autostart_command())
    if migrate and "--silent" not in sys.argv:
        try:
            register_startup(winapi)
            config.update(cfg, startup_configured=True)
        except OSError:
            logging.exception("Could not enable Start with Windows")
    def startup_status():
        command = winapi.autostart_command_value()
        return "registered" if command == autostart_command() else ("other" if command else "off")

    startup_lock = threading.Lock()

    def set_startup(enabled=None):
        with startup_lock:
            if enabled is None:
                enabled = not winapi.autostart_enabled()
            register_startup(winapi, enabled)
            config.update(cfg, startup_configured=True)
            return startup_status()

    server.set_startup = set_startup
    server.startup_status = startup_status
    def quit_app(icon=None, item=None):
        tracker.stop_event.set()
        widget.stop()

    server.quit_app = widget.quit_app = quit_app
    http_thread = threading.Thread(target=server.serve_forever, daemon=True)
    worker = threading.Thread(target=tracker.run, daemon=True)
    hotkey = threading.Thread(target=winapi.widget_shortcut, args=(lambda: cfg["widget_shortcut"],
                              widget.toggle_visible, tracker.stop_event), daemon=True)
    http_thread.start()
    worker.start()
    hotkey.start()

    def toggle_pause(icon, item):
        tracker.set_paused(not tracker.paused)
        widget.request_refresh()

    def toggle_widget(icon, item):
        widget.toggle_visible()

    def toggle_autostart(icon, item):
        set_startup()

    menu = pystray.Menu(
        pystray.MenuItem("Open dashboard", lambda: webbrowser.open(url), default=True),
        pystray.MenuItem("Show desktop widget", toggle_widget,
                         checked=lambda i: widget.visible),
        pystray.MenuItem("Pause tracking", toggle_pause, checked=lambda i: tracker.paused),
        pystray.MenuItem("Start with Windows", toggle_autostart,
                         checked=lambda i: winapi.autostart_enabled()),
        pystray.MenuItem("Open data folder", lambda: os.startfile(config.DATA_DIR)),
        pystray.MenuItem("Quit", quit_app),
    )
    icon = pystray.Icon("daybloom", icon_image(False), PRODUCT_NAME, menu)

    def watch(icon):
        # Keeps the tray icon & checkmarks in sync with dashboard and widget actions.
        if tracker.stop_event.is_set():
            icon.stop()
            return
        icon.visible = True
        shown_paused = False
        shown_startup = startup_status()
        shown_widget = widget.visible
        last_minute = None
        while not tracker.stop_event.wait(0.8):
            changed = False
            minute = int(tracker.clock() // 60)
            if tracker.paused != shown_paused or minute != last_minute:
                last_minute = minute
                shown_paused = tracker.paused
                total = store.today_total()
                icon.icon = icon_image(shown_paused, total)
                icon.title = f"Today: {fmt_duration(total)}" + (" (paused)" if shown_paused else "")
                widget.request_refresh()
                changed = True
            if widget.visible != shown_widget:
                shown_widget = widget.visible
                changed = True
            startup = startup_status()
            if startup != shown_startup:
                shown_startup = startup
                changed = True
            if changed:
                icon.update_menu()

    def run_tray():
        try:
            icon.run(setup=watch)
        except Exception:
            logging.exception("Windows tray unavailable. Use the dashboard to quit.")

    # pystray creates a setup thread that waits indefinitely if Windows
    # denies creation of its hidden window. Inherit daemon status for both.
    tray_thread = threading.Thread(target=run_tray, name=f"{PRODUCT_NAME} tray", daemon=True)
    try:
        tray_thread.start()
        if "--silent" not in sys.argv:
            webbrowser.open(url)
        widget.run()
    finally:
        tracker.stop_event.set()
        try:
            icon.stop()
        except Exception:
            logging.exception("Tray cleanup failed")
        tray_thread.join(timeout=2)
        server.shutdown()
        http_thread.join()
        server.server_close()
        worker.join()
        hotkey.join(timeout=2)
        with store.lock:
            store.db.close()


if __name__ == "__main__":
    main()
