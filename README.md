<h1 align="center">Daybloom</h1>

<p align="center">
  <strong>Where did the afternoon go?</strong><br>
  See how you spend time on Windows, down to the hour, app, and website.<br>
  No accounts, streaks, or limits. Your history stays on your PC.
</p>

<p align="center">
  <a href="#get-started"><strong>Get started</strong></a> &nbsp; · &nbsp;
  <a href="#explore-your-day">Dashboard</a> &nbsp; · &nbsp;
  <a href="#browser-extension">Browser extension</a> &nbsp; · &nbsp;
  <a href="#privacy-and-data">Privacy</a> &nbsp; · &nbsp;
  <a href="#development">Development</a>
</p>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/dashboard-dark.png">
  <img src="docs/images/dashboard-light.png" width="100%" alt="Daybloom dashboard showing a screen-time wheel, ranked Windows apps and an hourly chart">
</picture>

<p align="center"><em>Daily overview · Sample data · Windows 10 and 11, x64</em></p>

[Evaluation guide](docs/EVALUATION.md) &nbsp; / &nbsp; [Privacy](PRIVACY.md) &nbsp; / &nbsp; [Roadmap](ROADMAP.md)

## Get started

**Try it without tracking.** Open `docs/index.html` from the extracted folder to compare two themes side by side. Developers can [run the dashboard with sample data](docs/EVALUATION.md) and explore the charts.

1. Use **`Daybloom-1.9.0-Windows-x64.zip`** from the Windows build. If you have the source ZIP, follow [Run from source](#run-from-source).
2. Extract the **whole folder** somewhere permanent, such as `Documents\Daybloom`. Keep the bundled `extension` folder alongside the app.
3. Run **`Daybloom-1.9.0.exe`**. It includes Python 3.14 and opens your [local dashboard](http://127.0.0.1:8765). The build is unsigned. Keep Windows security protections enabled if it blocks the file.

**Start at sign-in.** On a fresh setup, enable **Settings → Start with Windows** once. Daybloom then starts quietly when you sign in. Keep the app in a permanent folder so Windows can find it.

**Closing the dashboard leaves tracking running.** Closing the widget only hides it. To stop tracking, choose **Settings → Quit** or right-click the widget and select **Quit Daybloom**.

## Explore your day

| Light | Dark |
| --- | --- |
| [Mint](docs/images/dashboard-light.png) | [Slate](docs/images/dashboard-dark.png) |
| [Blossom](docs/images/dashboard-blossom.png) | [Eclipse](docs/images/dashboard-eclipse.png) |
| [Lagoon](docs/images/dashboard-lagoon.png) | [Ember](docs/images/dashboard-ember.png) |
| [Studio](docs/images/dashboard-studio.png) | [Midnight](docs/images/dashboard-midnight.png) |

Choose **Dashboard themes** in the header or **Settings → Dashboard theme**. Choose System to follow Windows, or pick a light or dark palette. The browser saves this choice locally. Your widget theme stays independent.

Your overview shows the screen-time wheel, the activity chart, and a ranked table. Switch between **Apps** and **Websites**, or choose **View all** to search the full list. Pick a result for its details, then use **Back** to keep your search. On smaller windows, select **Hourly activity** or **Daily activity** to open the chart.

Select an hour to see which apps filled it. Switch to **Last 7 days** to compare days against your daily average, then select a day to see its breakdown. Switch to **Hours** to see the hourly pattern across the week. Open any app or website for details.

Choose **This month** for calendar-month totals. **Compare to last month** shows the previous month's bars and changes in the ranked table. The comparison uses matching dates through the same local time. When the previous month is shorter, the current total still includes every recorded day this month, and the comparison uses the dates shown under the change.

**Last 7 days** can compare against the previous seven days. Open **Insights** for monthly highlights, a calendar of recorded activity, and time by category. Select a date for its activity timeline, or pick a category in an app or website's details to correct the automatic choice. **Preview monthly recap** shows what will appear in a shareable image before you save it.

<table>
  <tr>
    <th width="50%">Dashboard themes</th>
    <th width="50%">Browser popup</th>
  </tr>
  <tr>
    <td align="center">
      <img src="docs/images/themes.png" width="520" alt="Eight light and dark themes with live previews">
    </td>
    <td align="center">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/images/popup-dark.png">
        <img src="docs/images/popup-light.png" width="266" alt="Extension popup showing time on the current site and a ranked website list">
      </picture>
    </td>
  </tr>
  <tr>
    <td valign="top">Preview a theme instantly. Pick Follow system to switch between Mint and Slate with Windows.</td>
    <td valign="top">Check the current site, switch between websites and apps, or pause tracking without leaving your tab.</td>
  </tr>
</table>

## Browser extension

The desktop app works on its own. By default, it records browser time without identifying sites when it has no matching tab report. The optional extension adds website names and time per site.

1. Open `chrome://extensions`, `edge://extensions`, or `brave://extensions`. Opera and Vivaldi also support the Chromium extension.
2. Enable **Developer mode** on the browser's extensions page. Choose **Load unpacked** and select the [extension](extension/) folder containing `manifest.json`.
3. With Daybloom running, open a regular website and click the extension icon. Check that the popup shows the current domain and the dashboard says **Browser connected**.

> [!IMPORTANT]
> **Private windows** require explicit browser permission for reliable detection. Enable **Allow in Incognito** or **Allow in InPrivate** in the extension's details to let it signal private browsing. It sends no private title or domain. Time can still appear as **Private browsing**. Without this permission, leave title saving and site estimates off to reduce the risk of recording private information.

<details>
<summary>How site matching works and why a website might be missing</summary>

The extension requests Chromium’s `favicon` permission to use icons already in the browser. It checks the local tracker before sharing a small icon. It never fetches the remote favicon URL. On upgrade, reload the extension and check that it is enabled.

The extension sends the ordinary active tab's title, hostname, and audio state to the local tracker. It keeps no tab history in extension storage. The tracker matches the foreground browser window against a recent report, valid for up to 75 seconds. Identical titles, multiple windows, and browser variants can make matches ambiguous.

Check **Save website domains**, confirm the extension is enabled, and reload it after updates. Keep only one copy enabled. Optional title-based estimates appear with an asterisk and can expose private page names.

</details>

## Widget themes

Open **Settings → Desktop widget → Browse themes** on Windows. Preview Glass, Studio, or Midnight, choose **Install** if needed, then **Apply**. **Download** saves the individual theme file. The catalog is available offline. Windows uses desktop acrylic where supported and switches to a solid panel if transparency is disabled.

## What counts as screen time?

| Situation | How Daybloom counts it |
| --- | --- |
| Typing, clicking, or moving the mouse | The foreground app gets the time, including on multi-monitor setups. |
| Several tabs or windows open | Only the focused window gets time. With the extension, the active tab can also identify the site. A background tab playing audio gets no separate time. |
| Walking away | After 3 minutes without input, the tracker subtracts those idle minutes. |
| Watching, presenting, or on a call | Full-screen activity, microphone or camera use, and audible tabs reported by the extension can keep time running for up to 2 hours without input. |
| Paused or locked | Tracking stops until you resume or unlock. |
| Sleep or hibernation | The tracker skips gaps longer than 10 seconds with the default one-second polling interval. Shorter gaps can count. |

These are the default thresholds. Controller input alone does not reset the idle timer.

## Privacy and data

Daybloom runs offline with no telemetry or cloud sync. The dashboard listens only on `127.0.0.1:8765`. Activity lives in `%LOCALAPPDATA%\Wellbeing\activity.db` (SQLite) and preferences in `config.json`. Use **Open data folder** in the tray to find them.

Windows app icons and matched website favicons are cached in the same database, with a combined 20 MiB limit on image bytes. Icons are omitted from exports and removed when the last associated session is deleted. Private and excluded sites never add icons. If an icon is unavailable, Daybloom uses a bundled logo or an initial. [Logo credits](wellbeing/web/brands/NOTICE.txt) · [License](wellbeing/web/brands/LICENSE.txt)

**History and exports are unencrypted.** Other programs running as your Windows user can read them. Window titles are off by default on new installs. Turning off **Save website domains** also suppresses browser titles.

- **Settings → Manage my data** exports sessions as CSV or JSON, reviews individual records, and deletes history by date range. **Back up history** exports sessions and category choices. Restoring a backup replaces that history. Deletion leaves previous exports intact.
- **Settings → Developer mode** reveals idle and passive thresholds, exclusions, retention, and diagnostics. This is separate from the browser's Developer mode. Save changes before hiding the panel. Saved rules stay active.

<details>
<summary>Exclusions, retention, and local access</summary>

Exclude apps by executable filename and sites by hostname. Domain rules include subdomains. The tracker filters excluded domains before caching reports. Rules apply going forward and leave existing sessions intact.

Retention of `0` keeps all history. A positive value counts today and deletes older sessions. Back up first. Deleting sessions does not securely erase disk sectors.

The local server checks the Host header, uses a content security policy, and checks Origin and `X-Wellbeing` on state-changing requests. Chromium extension origins can report tabs and pause tracking. These checks do not authenticate local programs.

</details>

<details>
<summary>Back up, update, or uninstall</summary>

**Back up** by choosing **Quit** in the tray, then copying `activity.db`, any accompanying `activity.db-wal` and `activity.db-shm` files, and `config.json` to a private location.

**Update** by quitting the old copy from the tray, extracting the new release, launching the new EXE, and reloading the matching extension. Check **Settings → Start with Windows**. The launcher keeps previous runtimes for rollback. See [START-HERE.txt](START-HERE.txt) for details.

**Uninstall** by turning off **Start with Windows**, quitting, removing the browser extension, and deleting the extracted folder. Delete `%LOCALAPPDATA%\Wellbeing` only if you also want to remove local history, settings, and runtimes.

</details>

## Development

### Run from source

On Windows, install Python 3.10+ with the Python launcher. From the repository root, run `install.bat` once. It creates a virtual environment, downloads [the dependencies](requirements.txt), and starts Daybloom. Use `start.bat` for later launches.

<details>
<summary>Architecture and release checks</summary>

[Windows activity tracking](wellbeing/tracker.py) feeds a [SQLite store](wellbeing/storage.py) in WAL mode. The [local HTTP server](wellbeing/server.py) serves a [vanilla HTML, CSS, and JavaScript dashboard](wellbeing/web/). The [Tkinter widget](wellbeing/widget.py) runs on the main thread alongside a detached pystray icon. The [Manifest V3 extension](extension/manifest.json) reports active tabs over loopback.

Run these from PowerShell after source setup. Install Node.js for the JavaScript checks and Chrome plus Playwright in the Python environment used by `python` for the browser checks.

```powershell
.\test.bat
python -m tests.ui_smoke
python -m tests.popup_smoke
.\.venv\Scripts\python.exe -m tests.load_smoke
```

[release.bat](release.bat) runs the checks, builds the Windows x64 packages, and verifies the archives, embedded runtime, and compiled launcher. The popup tests use simulated browser APIs. Before distributing a build, test an installed extension, sign-in startup, native tray quit and relaunch, and dragging between monitors with different scaling on a clean Windows account.

Build the preview MSI with `python packaging/build_installer.py` after the portable package is built and WiX 5 is available on PATH. A Firefox development ZIP is generated alongside the Chromium ZIP. Load it through **Debug Add-ons → Load Temporary Add-on** in Firefox.

</details>
