"""Turn a foreground window into (app name, title, website)."""
import re
import threading
import time

BROWSERS = {"chrome.exe": "Google Chrome", "msedge.exe": "Microsoft Edge",
            "firefox.exe": "Firefox", "brave.exe": "Brave", "opera.exe": "Opera",
            "vivaldi.exe": "Vivaldi"}
FRIENDLY = {"winword.exe": "Word", "excel.exe": "Excel", "powerpnt.exe": "PowerPoint",
            "outlook.exe": "Outlook", "olk.exe": "Outlook", "ms-teams.exe": "Microsoft Teams",
            "teams.exe": "Microsoft Teams", "explorer.exe": "File Explorer",
            "code.exe": "VS Code", "onenote.exe": "OneNote", "acrobat.exe": "Acrobat",
            "windowsterminal.exe": "Terminal", "whatsapp.root.exe": "WhatsApp",
            "whatsapp.exe": "WhatsApp", "whatsappdesktop.exe": "WhatsApp", **BROWSERS}

_SUFFIX = re.compile(
    r"(\s+and \d+ more pages?)?(\s+[-–—]\s+(Personal|Work|Profile \d+))?"
    r"\s+[-–—]\s+(\[InPrivate\]\s+[-–—]\s+)?"
    r"(Google Chrome|Microsoft Edge|Mozilla Firefox( Private Browsing)?|Brave|Opera|Vivaldi)$")
_PRIVATE = re.compile(r"\[InPrivate\]|\(Incognito\)|Private Browsing")


class TabReports:
    """Only a fresh, exact title match may attribute a domain or audio."""
    def __init__(self):
        self.lock = threading.Lock()
        self.latest = {}

    def put(self, title, domain, audible, incognito, excluded=False, browser=""):
        with self.lock:
            if incognito or excluded:
                title, domain, audible = "", "", False
            self.latest[browser] = (time.monotonic(), title, domain, audible, incognito, excluded)

    def clear(self):
        with self.lock:
            self.latest.clear()

    def recent(self, browser=None):
        with self.lock:
            if not self.latest:
                return None
            now = time.monotonic()
            for key, report in list(self.latest.items()):
                if now - report[0] >= 75:
                    del self.latest[key]
            if browser is None:
                return max(self.latest.values(), default=None, key=lambda row: row[0])
            return self.latest.get(browser, self.latest.get(""))

    def match(self, window_title, browser=None):
        report = self.recent(browser)
        if report:
            _, title, domain, audible, private, excluded = report
            if excluded:
                return None
            if private or (title and title == window_title and domain):
                return domain, audible, private
        return None


def app_name(exe, description=""):
    exe_l = exe.lower()
    if exe_l in FRIENDLY:
        return FRIENDLY[exe_l]
    if description and description.strip().casefold() == "whatsapp.root":
        return "WhatsApp"
    if description and len(description) <= 40:
        return description
    stem = exe[:-4] if exe_l.endswith(".exe") else exe
    return stem[:1].upper() + stem[1:] or "Unknown"


def guess_site(page_title):
    """Without the extension, the best clue is the last part of the page title."""
    parts = [p for p in re.split(r"\s+[-–—|·]\s+", page_title) if p.strip()]
    if not parts:
        return ""
    last = re.sub(r"^\(\d+\)\s*", "", parts[-1]).strip()
    return last if len(last) <= 40 else "Other pages"


def classify(exe, title, description, reports):
    """Returns (app, title, site, estimated, audible)."""
    title = title.replace("\u200b", "").strip()
    app = app_name(exe, description)
    if exe.lower() not in BROWSERS:
        return app, title, "", False, False
    page = _SUFFIX.sub("", title)
    tab = reports.match(page, exe.lower())
    if _PRIVATE.search(title) or (tab and tab[2]):
        return app, "", "Private browsing", False, bool(tab and tab[1])
    if tab:
        return app, page, tab[0], False, tab[1]
    return app, page, guess_site(page), True, False
