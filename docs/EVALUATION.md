# Evaluate Daybloom 1.9

Daybloom helps people who study, play and work on the same Windows PC answer a simple question. Which apps filled the last few hours? The wheel shows the split, the chart shows when it happened, and details open on demand. Tracking stays passive.

## Two-minute walkthrough

Open [the offline gallery](index.html) from the extracted folder. Compare Mint and Ember, then change either side. Both use the same synthetic sessions. Click a dashboard for the full image.

For an interactive demo, use a source checkout on Windows x64 with Python 3.14 and Chrome installed. Run these commands from the repository root. Dependency installation needs internet access.

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt playwright
.\.venv\Scripts\python.exe -m tests.product_preview --interactive
```

1. Find the 5 h 10 m total and open VS Code. It accounts for 1 h 40 m.
2. Return to Today and select the 11 AM bar. Find the app behind the peak.
3. Switch to Websites, then Last 7 days. Open a day to check the breakdown.
4. Choose a palette, reload, and check that the dashboard remembers it.
5. Close the demo window. The sample database lives in a temporary directory. The foreground tracker never starts. Use a test Windows account for OS settings such as startup.

Omit `--interactive` to regenerate screenshots in `build/preview`. The sample day is fixed for comparisons.

## Technical handoff

| Area | Where to start | What to verify |
| --- | --- | --- |
| Activity | `wellbeing/tracker.py`, `classify.py` | Idle, sleep and midnight boundaries. Only the foreground window receives credit. Browser title matching can be ambiguous. |
| Persistence | `wellbeing/storage.py`, `config.py` | SQLite WAL, atomic preferences, export and restore. The original Wellbeing data directory preserves upgrade continuity. |
| Desktop | `wellbeing/__main__.py`, `widget.py` | Tk owns the main thread. The tray runs separately. Exercise quit and immediate relaunch. |
| Dashboard | `wellbeing/server.py`, `web/`, `widget_themes.py` | Check loopback access rules, theme validation and browser-local preferences. |
| Extensions | `extension/`, `packaging/firefox_extension.py` | Install Chromium separately from the included folder. Firefox is a development build. |

Read [Privacy](../PRIVACY.md) before testing with real activity. Local history is sensitive.

## Release evidence

Install Node.js, activate the environment above and run `.\release.bat` from the repository root. The build uses the Windows .NET Framework x64 C# compiler. Review the test output before sharing anything from `dist/`.

- The Python suite exercises tracking, storage, access rules and themes. Windows smoke checks cover tray and dashboard shutdown.
- Chrome exercises the dashboard and a popup with simulated extension APIs. The load test seeds a large local history. Repeat measurements on target hardware.
- Packaging checks compare the archived assets against the checkout and run the extracted runtime and launcher self-tests. Record the commit, dependency versions and file hashes for each distributed build.

## Before wider distribution

- Test a clean install and an upgrade on Windows 10 and 11. Confirm one startup entry, retained history, extension pairing, mixed-DPI dragging and port release after quit. Exercise a real browser profile and private windows.
- Establish signing and update procedures. Pin build dependencies, inventory third-party notices, review contributor rights and choose a project license. The logo credits cover specific assets. The Daybloom name still needs clearance.
- Run a voluntary pilot. Ask participants whether they can find their busiest hour unaided, whether they return after a week and what would justify paying. Record only feedback they choose to share. Keep histories and screenshots private.

The demo establishes product behavior. User counts, retention, revenue and willingness to pay remain unverified. See the [roadmap](../ROADMAP.md) for planned work.
