<h1 align="center">Wellbeing</h1>

<p align="center">
  <strong>Where did the afternoon go?</strong><br>
  See how you spend time on Windows, down to the hour, app, and website.<br>
  Your full history stays on your PC. Pair an Android phone to see a summary.
</p>

<p align="center">
  <a href="#get-started"><strong>Get started</strong></a> &nbsp; · &nbsp;
  <a href="#explore-your-day">Dashboard tour</a> &nbsp; · &nbsp;
  <a href="#android-companion">Android</a> &nbsp; · &nbsp;
  <a href="#browser-extension">Browser extension</a> &nbsp; · &nbsp;
  <a href="#privacy-and-data">Privacy</a> &nbsp; · &nbsp;
  <a href="#development">Development</a>
</p>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/dashboard-dark.png">
  <img src="docs/images/dashboard-light.png" width="100%" alt="Wellbeing dashboard showing monthly PC screen time, comparison bars, and changes for ranked apps">
</picture>

<p align="center"><em>Monthly overview · Sample data · Windows 10 and 11, x64</em></p>

## Get started

> [!NOTE]
> The screenshots and GIFs show the preview in this branch, using sample activity. For monthly comparisons, widget themes and Android pairing, use a build from this branch or [run from source](#run-from-source). Older Windows releases may lack these features.

1. Look for **`Wellbeing-1.7.0-Windows-x64.zip`** under [GitHub Releases](https://github.com/ApurvSharma05/wellbeing-tracker/releases). If you have the source ZIP, follow [Run from source](#run-from-source).
2. Extract the **whole folder** somewhere permanent, such as `Documents\Wellbeing`. Keep the bundled `extension` folder alongside the app.
3. Run **`Wellbeing-1.7.0.exe`**. It includes Python 3.14 and opens your [local dashboard](http://127.0.0.1:8765). The build is unsigned. Keep Windows security protections enabled if it blocks the file.

**Start at sign-in.** On a fresh setup, enable **Settings → Start with Windows** once. Wellbeing then starts quietly when you sign in. Keep the app in a permanent folder so Windows can find it.

**Closing the dashboard leaves tracking running.** Closing the widget only hides it. To stop tracking, choose **Settings → Quit** or right-click the widget and select **Quit Wellbeing**.

## Explore your day

<details>
<summary>Watch the dashboard tour · 15 seconds</summary>

![Windows dashboard switching from today to the last seven days, comparing months, then opening the activity calendar and monthly recap](docs/images/dashboard-tour.gif)

</details>

Your overview shows screen time, the activity chart, and a ranked table. Switch between **Apps** and **Websites**, or choose **View all** to search the full list. Pick a result for its details, then use **Back** to keep your search. On smaller windows, select **Hourly activity** or **Daily activity** to open the chart.

Select an hour to see which apps filled it. Switch to **Last 7 days** to compare days against your daily average, then select a day to see its breakdown. Switch to **Hours** to see the hourly pattern across the week. Open any app or website for details.

Choose **This month** for calendar-month totals. **Compare to last month** shows the previous month's bars and changes in the ranked table. The comparison uses matching dates through the same local time. When the previous month is shorter, the current total still includes every recorded day this month, and the comparison uses the dates shown under the change.

**Last 7 days** can compare against the previous seven days. Open **Insights** for monthly highlights, a calendar of recorded activity, and time by category. Select a date for its activity timeline, or pick a category in an app or website's details to correct the automatic choice. **Preview monthly recap** shows what will appear in a shareable image before you save it.

<table>
  <tr>
    <th width="50%">Glass desktop widget</th>
    <th width="50%">Browser popup</th>
  </tr>
  <tr>
    <td align="center">
      <img src="docs/images/widget-glass.png" width="296" alt="Translucent Windows widget with today's total, three most used apps and a pause button">
    </td>
    <td align="center">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/images/popup-dark.png">
        <img src="docs/images/popup-light.png" width="266" alt="Extension popup showing time on the current site and a ranked website list">
      </picture>
    </td>
  </tr>
  <tr>
    <td valign="top">Drag to move it. Double-click the time to open the dashboard. Right-click to change the size, opacity or theme.</td>
    <td valign="top">Check the current site, switch between websites and apps, or pause tracking without leaving your tab.</td>
  </tr>
</table>

## Browser extension

The desktop app works on its own. By default, it records browser time without identifying sites when it has no matching tab report. The optional extension adds website names and time per site.

1. Open `chrome://extensions`, `edge://extensions`, or `brave://extensions`. Opera and Vivaldi also support the Chromium extension.
2. Enable **Developer mode** on the browser's extensions page. Choose **Load unpacked** and select the [extension](extension/) folder containing `manifest.json`.
3. With Wellbeing running, open a regular website and click the extension icon. Check that the popup shows the current domain and the dashboard says **Browser connected**.

> [!IMPORTANT]
> **Private windows** require explicit browser permission for reliable detection. Enable **Allow in Incognito** or **Allow in InPrivate** in the extension's details to let it signal private browsing. It sends no private title or domain. Time can still appear as **Private browsing**. Without this permission, leave title saving and site estimates off to reduce the risk of recording private information.

<details>
<summary>How site matching works and why a website might be missing</summary>

The extension requests Chromium’s `favicon` permission to use icons already in the browser. It checks the local tracker before sharing a small icon. It never fetches the remote favicon URL. On upgrade, reload the extension and check that it is enabled.

The extension sends the ordinary active tab's title, hostname, and audio state to the local tracker. It keeps no tab history in extension storage. The tracker matches the foreground browser window against a recent report, valid for up to 75 seconds. Identical titles, multiple windows, and browser variants can make matches ambiguous.

Check **Save website domains**, confirm the extension is enabled, and reload it after updates. Keep only one copy enabled. Optional title-based estimates appear with an asterisk and can expose private page names.

</details>

## Android companion

The Android app displays **PC screen time**. The ring shows today's total and how the time splits across apps. Your phone receives totals and up to three app names over an encrypted local connection.

<p align="center">
  <img src="docs/images/android-dashboard.png" width="620" alt="Android in light and dark mode showing 3 hours 26 minutes of PC use, yesterday's total and the last seven days">
</p>

### Connect your phone

1. Install the Android companion on Android 8 or later. Connect the phone and PC to the same private Wi-Fi.
2. On Windows, open **Settings → Android companion**. Choose the PC's Wi-Fi address, then **Start sharing → Download pairing file**.
3. Transfer `wellbeing-pairing.json` privately, for example over USB. Anyone with this file on your network can fetch the summary while sharing is active.
4. On Android, tap **Open Wellbeing file** and select the file. Look for **Synced** under the app list. Tap **Refresh from PC** to check for new activity.
5. Tap **Add home screen widget** and choose a size, or use the widget picker on your home screen.

<details>
<summary>Watch the Android tour · 12 seconds</summary>

<p align="center">
  <img src="docs/images/android-tour.gif" width="288" alt="Android setup screen, synced PC dashboard, widget size picker and Glass widgets on the home screen">
</p>

</details>

### Home screen widgets

<p align="center">
  <img src="docs/images/android-widgets.png" width="620" alt="Two Android home screens showing all eight Glass sizes, from a 1 × 1 screen time ring to a 4 × 2 bar chart">
</p>

Choose one to four columns and one or two rows. The 1 × 1 widget shows total PC screen time. The other sizes show the total first, followed by up to three apps as space allows. Each app bar shows its share of the full day's recorded PC time. Tap a widget for the date, totals and last sync time. The launcher controls exact dimensions, especially on Android 11 and earlier.

**After sleep or restart**, Wellbeing resumes sharing when the saved PC address is available. Enable **Settings → Start with Windows** to launch it when you sign in. Android keeps the last summary while the PC is offline and automatically retries while the app is open. The home-screen widget resumes on its next Android update, typically about every 30 minutes. Tap **Refresh from PC** to check immediately.

**If the PC's Wi-Fi address changes**, choose **Stop sharing**, then start sharing on the new address and import the new pairing file on Android. **Disconnect PC** clears the previous connection and cached summary on that phone. **Stop sharing** on Windows revokes the old pairing for all phones. If you paired using the earlier preview, pair once with the updated Windows app. For a one-time copy, choose **Export snapshot**. [Privacy details](PRIVACY.md)

## Widget themes

Open **Settings → Desktop widget → Browse themes** on Windows or **Widget theme packs** on Android. Preview Glass, Studio, or Midnight, choose **Install** if needed, then **Apply**. **Download** saves the individual theme file. The catalog is available offline. Windows uses desktop acrylic where supported and switches to a solid panel if transparency is disabled. Android starts with Glass and uses a translucent tint because standard launcher widgets cannot blur the wallpaper.

<details>
<summary>See the Android size picker and theme gallery</summary>

<p align="center">
  <img src="docs/images/android-options.png" width="620" alt="Android widget sizes from 1 × 1 to 4 × 2 and the theme gallery with Glass selected">
</p>

</details>

## What counts as screen time?

| Situation | How Wellbeing counts it |
| --- | --- |
| Typing, clicking, or moving the mouse | The foreground app gets the time, including on multi-monitor setups. |
| Several tabs or windows open | Only the focused window gets time. With the extension, the active tab can also identify the site. A background tab playing audio gets no separate time. |
| Walking away | After 3 minutes without input, the tracker subtracts those idle minutes. |
| Watching, presenting, or on a call | Full-screen activity, microphone or camera use, and audible tabs reported by the extension can keep time running for up to 2 hours without input. |
| Paused or locked | Tracking stops until you resume or unlock. |
| Sleep or hibernation | The tracker skips gaps longer than 10 seconds with the default one-second polling interval. Shorter gaps can count. |

These are the default thresholds. Controller input alone does not reset the idle timer.

## Privacy and data

Wellbeing runs offline with no telemetry or cloud sync. The dashboard listens only on `127.0.0.1:8765`. Activity lives in `%LOCALAPPDATA%\Wellbeing\activity.db` (SQLite) and preferences in `config.json`. Use **Open data folder** in the tray to find them.

Windows app icons and matched website favicons are cached in the same database, with a combined 20 MiB limit on image bytes. Icons are omitted from exports and removed when the last associated session is deleted. Private and excluded sites never add icons. If an icon is unavailable, Wellbeing uses a bundled logo or an initial. [Logo credits](wellbeing/web/brands/NOTICE.txt) · [License](wellbeing/web/brands/LICENSE.txt)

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

On Windows, install Python 3.10+ with the Python launcher. From the repository root, run `install.bat` once. It creates a virtual environment, downloads [the dependencies](requirements.txt), and starts Wellbeing. Use `start.bat` for later launches.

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

Build the preview MSI with `python packaging/build_installer.py` after the portable package is built and WiX 5 is available on PATH. The Android companion builds from `android` with `gradlew.bat :app:assembleDebug` using JDK 21 and Android SDK 36. A Firefox development ZIP is generated alongside the Chromium ZIP. Load it through **Debug Add-ons → Load Temporary Add-on** in Firefox.

</details>
