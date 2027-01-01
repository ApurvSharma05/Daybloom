<div align="center">

<h1>Daybloom</h1>

<p>
  <strong>A calm, private Windows screen-time tracker.</strong><br>
  See where your time goes across apps, websites, and hours — with no accounts, no cloud, and no limits.
</p>

<p>
  <a href="#get-started"><strong>Get started</strong></a> &nbsp;·&nbsp;
  <a href="#dashboard">Dashboard</a> &nbsp;·&nbsp;
  <a href="#desktop-widget">Widget</a> &nbsp;·&nbsp;
  <a href="#insights--calendar">Insights &amp; Calendar</a> &nbsp;·&nbsp;
  <a href="#themes">Themes</a> &nbsp;·&nbsp;
  <a href="#browser-extension">Extension</a> &nbsp;·&nbsp;
  <a href="#privacy--data">Privacy</a> &nbsp;·&nbsp;
  <a href="#development">Development</a>
</p>

<p>
  <img alt="Version 1.9.1" src="https://img.shields.io/badge/version-1.9.1-066957?style=flat-square">
  <img alt="Windows 10 and 11" src="https://img.shields.io/badge/Windows-10%20%2F%2011%20x64-182b2a?style=flat-square">
  <img alt="Python 3.14" src="https://img.shields.io/badge/Python-3.10%2B-3776ab?style=flat-square">
  <img alt="Local only" src="https://img.shields.io/badge/storage-local%20SQLite-087a62?style=flat-square">
</p>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/dashboard-dark.png">
  <img src="docs/images/dashboard-light.png" width="100%" alt="Daybloom dashboard showing the screen-time wheel, ranked Windows apps, and hourly activity chart">
</picture>

<p><em>Daily overview &nbsp;·&nbsp; Synthetic sample data &nbsp;·&nbsp; Windows 10 &amp; 11, x64</em></p>

</div>

---

## Why Daybloom?

Most screen-time tools want an account, lock you out of apps, or drown you in guilt-driven charts. Daybloom stays out of your way and answers two simple questions:

1. **Where did my time go?** — wheel, ranked apps/websites, and hourly activity on one screen.
2. **Is that typical for me?** — matched-period comparisons, layered Insights, and a GitHub-style calendar heatmap.

Everything runs locally on `127.0.0.1:8765`. No telemetry, no external analytics, no CDN assets, no mandatory accounts, and no app blockers.

---

## Get started

### Run from source (recommended for `1.9.1`)

Install **Python 3.10+** (with the Python launcher `py`) on Windows 10 or 11.

```powershell
git clone https://github.com/ApurvSharma05/Daybloom.git
cd Daybloom
.\install.bat
```

`install.bat` creates `.venv`, installs [requirements.txt](requirements.txt), and launches Daybloom at `http://127.0.0.1:8765/`. For later launches, run **`start.bat`**.

### Try it on sample data first

Want to explore without tracking your own PC? Open [docs/index.html](docs/index.html) offline to compare themes side by side, or run the interactive demo on a temporary synthetic database:

```powershell
.\.venv\Scripts\python.exe -m pip install playwright
.\.venv\Scripts\python.exe -m tests.product_preview --interactive
```

### Everyday controls

- **Start with Windows**: Enable **Settings → Start with Windows** once to start quietly at sign-in.
- **Closing the dashboard** keeps tracking running in the tray.
- **Closing the widget** only hides it (`Ctrl+Alt+W` toggles visibility if enabled in Settings).
- **To quit completely**: Choose **Settings → Quit**, right-click the widget → **Quit Daybloom**, or quit from the system tray.

---

## Dashboard

The overview fits a standard laptop viewport (down to `1366 × 648` with browser chrome and taskbar visible) without scrolling:

- **Screen-time wheel**: Proportional split across top apps with local logos and crisp click-through to details.
- **Most used**: Switch between **Apps** and **Websites**, or open **View all** to search the full ranked list. Going **Back** keeps your search query.
- **Activity chart**: Click any hour bar to see which apps filled it. Switch to **Last 7 days** or **This month** for daily totals, daily averages, and **matched-period comparisons** through the same local clock time.
- **42 bundled offline logos**: Common apps and sites (`VS Code`, `Figma`, `Brave`, `Spotify`, `Discord`, `Notion`, `WhatsApp` / `WhatsApp.Root`, `chess.com`, and more) plus Windows executable/shortcut icon discovery and monogram fallbacks. [Logo credits](daybloom/web/brands/NOTICE.txt) · [License](daybloom/web/brands/LICENSE.txt)

---

## Desktop widget

A native floating widget redesigned around the time total — clean rounded surfaces, zero harsh outlines, 4× supersampled rings, and real app icons across **100%–200% Windows DPI scaling**.

<p align="center">
  <img src="docs/images/widget-preview.png" width="100%" alt="Daybloom desktop widget showing Minimal, Compact (resting, hover, and paused), and Detailed layouts in dark and light themes">
</p>

Right-click the widget → **Layout** to switch anytime:

| Layout | Approximate size | What it shows |
| --- | --- | --- |
| **Minimal** | `160 × 56` | Ring, total time, and subtle status dot + label |
| **Compact** *(default)* | `280 × 72` | 44 px ring, prominent total, live app icon & truncated name, borderless **Pause** / **Open** controls revealed on hover or focus (**Resume** stays visible when paused) |
| **Detailed** | `252 × 315` | Status header, horizontal ring + total hero, steady top-3 app list with real icons and bars, **Dashboard** & **Pause** actions |

Dragging, position persistence, **Always on top**, opacity presets, independent widget theme packs (including **Glass** with native acrylic where supported), **Reset position**, **Hide widget**, and **Quit Daybloom** are all available from the context menu. Privacy states (`Paused`, `Away`, `Locked`, `Excluded`, `Offline`) never leave the previous app name or icon visible.

---

## Insights & Calendar

Insights uses progressive disclosure so the first glance takes five seconds.

<table>
  <tr>
    <th width="50%">Insights overview (Layer 1)</th>
    <th width="50%">Yearly activity heatmap (Layer 2)</th>
  </tr>
  <tr>
    <td>
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/images/insights-dark.png">
        <img src="docs/images/insights-light.png" width="100%" alt="Insights overview with headline comparison, two observations, rolling 30-day heatmap, and four navigation cards">
      </picture>
    </td>
    <td>
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/images/calendar-dark.png">
        <img src="docs/images/calendar-light.png" width="100%" alt="GitHub-style yearly activity heatmap with month labels, fixed 5-band scale, and list view toggle">
      </picture>
    </td>
  </tr>
  <tr>
    <td valign="top">Inherits the selected dashboard range. One comparison headline, at most two supporting facts, a rolling <strong>30-day heatmap preview</strong>, and four focused destinations.</td>
    <td valign="top">GitHub-inspired Sunday-first grid (52–54 week columns, handles leap years), clickable month headers, quarter reflow on narrow screens, and an accessible <strong>Show as list</strong> toggle.</td>
  </tr>
</table>

- **Trends**: Daily screen-time bars with optional previous-period comparison (select any bar for its timeline).
- **Activity**: Hourly distribution across the selected period with clickable peak callout and hour breakdown.
- **Breakdown**: Tabbed **Apps**, **Websites**, and **Categories** view with manual category overrides stored locally.
- **Calendar**: **Month** and **Year** views powered by a single bounded read-only endpoint (`GET /api/calendar?from=YYYY-MM-DD&to=YYYY-MM-DD`, ≤ 366 days, daily totals only — no app names, titles, or domains).
- **Honest fixed scale**: `< 1h`, `1h–< 3h`, `3h–< 5h`, `5h–< 8h`, and `8h+` stay consistent across every month and year. Days without rows render as **hollow dashed cells** ("no recorded activity") rather than pretending tracking coverage was confirmed zero.
- **Full keyboard navigation**: Single tab stop, roving arrow keys, `Home`/`End`, `Enter` to open the daily timeline, and `Escape` closing only the active layer.
- **Monthly recap**: Local canvas export with privacy toggles (**Include top website** and **Hide app and site names**).

---

## Themes

Eight curated palettes plus **Follow system** (switches automatically between **Mint** and **Slate** with Windows), with semantic CSS tokens, WCAG-aware button/heatmap contrast, subtle scrollbars, and reduced-motion support (`≤ 140 ms` transitions).

| Light | Dark |
| --- | --- |
| [Mint](docs/images/dashboard-light.png) | [Slate](docs/images/dashboard-dark.png) |
| [Blossom](docs/images/dashboard-blossom.png) | [Eclipse](docs/images/dashboard-eclipse.png) |
| [Lagoon](docs/images/dashboard-lagoon.png) | [Ember](docs/images/dashboard-ember.png) |
| [Studio](docs/images/dashboard-studio.png) | [Midnight](docs/images/dashboard-midnight.png) |

<table>
  <tr>
    <th width="58%">Dashboard theme picker</th>
    <th width="42%">Browser extension popup</th>
  </tr>
  <tr>
    <td align="center">
      <img src="docs/images/themes.png" width="100%" alt="Eight light and dark dashboard themes with Match widget theme button">
    </td>
    <td align="center">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/images/popup-dark.png">
        <img src="docs/images/popup-light.png" width="256" alt="Extension popup showing current site, top websites, and pause toggle">
      </picture>
    </td>
  </tr>
  <tr>
    <td valign="top">Saved locally in your browser. Your widget keeps its own theme independently — click <strong>Match widget theme</strong> anytime to sync them explicitly.</td>
    <td valign="top">See time on the current site, switch between websites and apps, or pause tracking without leaving your tab.</td>
  </tr>
</table>

---

## Browser extension

Daybloom works on its own without an extension. Install the optional extension to attribute browser time to individual websites and pick up cached favicons locally.

1. Open `chrome://extensions`, `edge://extensions`, or `brave://extensions` (Opera and Vivaldi also work).
2. Enable **Developer mode**, click **Load unpacked**, and select the [extension/](extension/) folder containing `manifest.json`.
3. Open a normal website and click the Daybloom icon — confirm it shows the domain and the dashboard footer reads **Browser connected**.

> [!IMPORTANT]
> **Private windows**: Enable **Allow in Incognito** / **Allow in InPrivate** on the extension's details page so it can signal private browsing without sending any title or domain. Private time can still be logged as **Private browsing**.

<details>
<summary>How site matching and favicons work</summary>

- The extension sends only the ordinary active tab's title, hostname, and audio state over `http://127.0.0.1:8765` (valid for up to 75 seconds). No tab history is persisted in extension storage.
- Chromium's private `_favicon` cache is queried **only locally** after the tracker approves the matched domain — remote favicon URLs are never fetched. Firefox has no `_favicon` API, so Firefox relies on bundled logos or monograms.
- Excluded domains and private tabs never save or request icons.
- After updating Daybloom, click **Reload** on your browser's extensions page so both run `1.9.1`.

</details>

---

## What counts as screen time?

| Situation | How Daybloom counts it |
| --- | --- |
| Typing, clicking, or moving the mouse | Credited to the foreground window, including multi-monitor setups |
| Multiple tabs or windows open | Only the focused window gets time (background audio tabs get no separate credit) |
| Walking away | After 3 minutes idle (configurable), those idle minutes are subtracted |
| Watching, presenting, or on a call | Full-screen activity, mic/camera use, and audible tabs can keep time running for up to 2 hours without input |
| Paused or locked | Tracking stops immediately until you resume or unlock |
| Sleep or hibernation | Gaps longer than 10 seconds (at default 1 s polling) are skipped |

---

## Privacy & data

- **Upgrading** — Daybloom reuses an existing profile in its original location. Older backups and theme packs remain readable.
- **100% local**: Data lives in `%LOCALAPPDATA%\Daybloom\activity.db` (SQLite, **WAL mode**) and preferences in `config.json`.
- **No external runtime requests**: Loopback binding (`127.0.0.1:8765`), `Host` validation, strict `Content-Security-Policy`, `Origin` + `X-Daybloom` POST checks, `no-store`, and `nosniff`.
- **Titles off by default**: New installs leave window title saving disabled. Turning off **Save website domains** also suppresses browser titles.
- **Full data ownership**: Export **CSV** or **JSON**, create and restore validated **backups**, delete individual sessions from the timeline, delete date ranges, or wipe all history from **Settings → Manage my data**.
- **Developer mode**: Idle/passive thresholds, app/domain exclusions, retention days, and diagnostics stay tucked behind **Settings → Developer mode**. Common settings, privacy, startup, pause, and quit stay right up front.
- **Plaintext local storage**: Other programs running under your Windows user can read `activity.db` and exports — keep backups private.

See [PRIVACY.md](PRIVACY.md) for full details.

---

## Performance (100,000 synthetic sessions)

Measured with `tests.load_smoke` on **Windows 11 (`10.0.26300`) · Python 3.14.5** across 30 warm runs:

| Metric | Measured | Target |
| --- | ---: | ---: |
| 30-day calendar query (`GET /api/calendar`) | **256.8 ms** p95 *(184.7 ms p50)* | `< 500 ms` |
| 1-year calendar query (`GET /api/calendar`) | **502.2 ms** p95 *(373.0 ms p50)* | `< 1.5 s` |
| Concurrent DB writes (during annual reads) | **7.2 ms** p95 *(12.1 ms mixed)* | `< 100 ms` |
| CSV export (100,000 rows) | **4.58 s** | — |
| `PRAGMA quick_check` | **ok** | `ok` |

---

## Development

### Architecture

- `daybloom/tracker.py` & `classify.py` — foreground polling, idle/passive detection, browser tab matching, app normalization
- `daybloom/storage.py` — SQLite WAL store, shared civil-day bucketing, bounded calendar totals, backup/restore, export
- `daybloom/server.py` — loopback HTTP server with CSP, Host, Origin, and `X-Daybloom` protections
- `daybloom/web/` — vanilla HTML, CSS, and JavaScript dashboard (zero build step, zero frameworks)
- `daybloom/widget.py` & `widget_themes/` — Tkinter floating desktop widget with Minimal, Compact, and Detailed layouts
- `daybloom/icons.py` & `logos.py` — Windows icon/shortcut extraction and 42 offline brand logos
- `extension/` — Chromium Manifest V3 extension (plus Firefox development ZIP generator in `packaging/firefox_extension.py`)

### Running tests

```powershell
# Unit & Windows lifecycle tests
.\.venv\Scripts\python.exe -m unittest discover -s tests -t .
.\.venv\Scripts\python.exe -m tests.windows_smoke

# JavaScript & extension checks (requires Node.js)
node --check daybloom/web/app.js
node --check extension/background.js
node --check extension/popup.js
node tests/extension_test.js

# Browser UI & visual preview checks (requires Chrome + Playwright)
python -m tests.ui_smoke
python -m tests.popup_smoke
python -m tests.product_preview

# 100,000-session benchmark
.\.venv\Scripts\python.exe -m tests.load_smoke
```

### Packaging

Run `.\release.bat` on Windows x64 (uses .NET Framework's C# compiler) to build portable EXE, Windows ZIP, Chromium extension ZIP, and Firefox dev ZIP. Build the preview MSI with `python packaging/build_installer.py` when WiX 5 is installed. See [START-HERE.txt](START-HERE.txt) for upgrade and rollback steps.

---

## Documentation

- [Daybloom v2 Execution Plan](docs/DAYBLOOM_V2.md)
- [v2 Progress & Benchmark Log](docs/V2_PROGRESS.md)
- [Evaluation Guide](docs/EVALUATION.md)
- [Privacy Policy](PRIVACY.md)
- [Roadmap](ROADMAP.md)
- [Setup & Rollback (`START-HERE.txt`)](START-HERE.txt)
