# Digital Wellbeing (local screen-time tracker for Windows)

Passive screen-time tracking. No accounts, cloud, limits, blockers or alerts.

## Packaged build
See START-HERE.txt for the x64 Windows application and update instructions.
The launcher uses Windows .NET Framework and extracts one private runtime per build
under the local Wellbeing folder. It runs bundled pythonw.exe in isolated mode.
Updates leave earlier runtimes in place. No automatic updater or signing is included.

## Install from source (Windows 10/11)
1. Install Python 3.10 or newer from python.org (keep the "py launcher" option ticked).
2. Unzip this folder somewhere permanent, such as `C:\Tools\wellbeing-tracker`.
3. Double-click `install.bat`. It needs internet once, to download two libraries (pystray, Pillow).
4. Look for the ring icon in the system tray (it may be under the ^ arrow).

Right-click the icon: Open dashboard, Show desktop widget, Pause tracking, Start with Windows, Open data folder, Quit.
The first normal launch registers the current user's Windows sign-in command. Use
`enable-startup.bat` to register it again if the folder moves. The command launches
the virtual environment's pythonw.exe with run.pyw --silent. It respects the saved
widget visibility and does not open a browser. Untick Start with Windows to disable.
The tray tooltip shows today's total and the inner arc represents a fraction of 24 hours.

Later launches: `start.bat`. Dashboard: http://127.0.0.1:8765

## Desktop widget
A lightweight, draggable floating companion widget matching the dashboard design: smiling flower logo, live tracking indicator, lavender gradient hero card with the cloud headphone mascot and screen-time total, top 3 apps with pastel icon badges and rounded progress bars, and **Open dashboard** / **Pause** controls. Compact mode turns it into a slim pill with a miniature cloud mascot, screen-time total, live status indicator, and quick icon controls.

- **Drag** anywhere on the widget to move it (position saves automatically and stays inside the monitor work area).
- **Double-click** the hero card (or compact mascot) to open the full dashboard.
- **Right-click** the widget for Compact mode, Always on top, Opacity (75%–100%), Theme (System/Dark/Light), Reset position, and Hide widget.
- Show or hide it anytime from the system tray menu (**Show desktop widget**) or the dashboard header (**Widget** button).
- Launch with `--no-widget` to start hidden, or run standalone via `python -m wellbeing.widget`.

## Real website domains (recommended)
Reload the unpacked extension after updating. Without a fresh report only browser time is saved by default.
1. Open `chrome://extensions`, `edge://extensions`, or `brave://extensions` and turn on Developer mode.
2. Choose "Load unpacked" and pick the `extension` folder.
3. Click the Wellbeing toolbar icon anytime to see today's total, the active tab domain being reported (or `Private browsing · Not saved`), top 3 apps, connection status, quick **Open dashboard** / **Pause** buttons.
4. To keep private windows private, open the extension's Details and turn on
   "Allow in Incognito" / "Allow in InPrivate". Private tabs are then saved as
   "Private browsing" with no title or domain.

Chrome, Edge, Brave, Opera, and Vivaldi are supported by the extension. Firefox only has optional title estimates.

## What counts as screen time
- The window in front, while you have used the keyboard or mouse in the last 3 minutes.
- When you go idle, those 3 minutes are removed again.
- Calls (mic or camera in use), full-screen video or presentations, and audible browser
  tabs (with the extension) keep counting, for up to 2 hours without any input.
- Lock screen, sleep and paused time are never counted.

## Dashboard and Developer mode

Use Today, Yesterday or Last 7 days to change the overview. Select App breakdown
for the donut or open a bar, app or site for more detail. When app titles are off,
the app detail view shows usage by hour. Theme and Developer mode are local to
this browser profile. The dashboard illustration is bundled and loads offline.

Open Settings for appearance and privacy. Manage my data contains exports and
history deletion. Switch on Developer mode to edit idle time, passive time,
estimates, exclusions and retention, and inspect version, startup and browser
status. Save before hiding the advanced panel. Hiding it discards pending edits
to these fields and keeps saved rules active. This switch only changes the UI.

## Privacy and settings
Open Settings on the dashboard at http://127.0.0.1:8765. Only this loopback address
is used. The port is fixed. Settings apply without restarting. The SQLite database
and config.json live in %LOCALAPPDATA%\Wellbeing. Quit before manually editing files.
A damaged config must be repaired before collection resumes.

- Database contents and exports are plaintext. Window titles default off for new installs.
  Existing title preferences are preserved. Estimates require title and domain storage
  and no domain exclusions. They may expose private names when private mode is undetected.
- The extension sends active ordinary tab metadata to localhost for matching. It sends
  no private title or domain and keeps no tab history in extension storage. Enable private
  access for reliable private-mode signalling. Excluded domains are filtered on receipt
  before the report is cached. Exclusions do not erase existing sessions.
- Matching uses a recent report per detected browser for up to 75 seconds. Browser identity is best effort. Some Chromium variants identify as Chrome. Identical titles and
  simultaneous browser windows can be ambiguous. Unknown pages count as browser time.
- Exclude executables by filename and domains by hostname. Subdomains are included.
  Turn off domain storage to suppress browser titles and websites together.
- Retention 0 keeps all activity. Positive days include today and delete older sessions.
  Export all sessions to JSON or CSV (Unix seconds). CSV protects formula-like cells.
  Delete history before a local date or erase all sessions after confirmation. This
  is logical deletion, not secure erasure of disk sectors or existing exports.
- Local programs with user access can read stored history. The health check identifies the expected service but does not authenticate it. The dashboard uses Host
  and Origin checks and the X-Wellbeing header. Extension origins can report and pause.

## Known limits
- Game-controller input does not count as activity.
- Time is credited to the focused window only, not to a second monitor you are reading.

## Uninstall
Untick "Start with Windows", Quit, remove the extension, delete this folder and
`%LOCALAPPDATA%\Wellbeing`.

## Tests
`python -m unittest discover -s tests -t .`

Optional checks from the project root:
- python -m tests.windows_smoke (real Tk, temporary server and simulated tray)
- python -m tests.windows_smoke --native-tray (normal Windows desktop session)
- node tests/extension_test.js (simulated extension payloads)
- python -m tests.ui_smoke (requires Playwright and installed Chrome)

## Release checks
Run release.bat for the complete local automated cycle. It needs Node, Chrome and Playwright.
For individual checks run test.bat, python -m tests.popup_smoke, python -m tests.ui_smoke and
.venv/Scripts/python.exe -m tests.load_smoke. The load check uses a disposable
100,000-row database. Build on Windows x64 using .venv/Scripts/python.exe
packaging/build.py, then run .venv/Scripts/python.exe packaging/verify.py.
This tests the embedded application and the compiled launcher separately, with simulated tray input.
For manual acceptance run the EXE on a clean Windows account, verify tray Quit
and relaunch, real browser extension connection, sign-in launch and mixed-DPI
dragging. Check application signing and deployment policy before distribution.
