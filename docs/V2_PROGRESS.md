# Daybloom v2 Progress Log

Updated: 2026-12-31 · Release version: `1.9.0` (tagged `v1.9`).

All existing uncommitted Codex work was preserved.

---

## Sprint 1 — Desktop Widget Redesign

### Changes implemented
- Redesigned `wellbeing/widget.py` with three stable layouts:
  - **Minimal** (`160 × 56` logical inner px; `162 × 58` with 1 px fallback border): 36 px ring, baseline-aligned duration readout, subtle status dot + label.
  - **Compact** (default; `280 × 72` logical inner px; `282 × 74` with 1 px fallback border): 44 px 4× supersampled donut ring, prominent total, real current-app icon (or rounded monogram fallback), truncated app name, and fixed-width trailing action rail (`Pause`/`Resume` and `Open dashboard`). Controls reveal on hover or keyboard focus; **Resume** stays visible while paused without shifting the layout.
  - **Detailed** (`252 × 315` logical inner px; `254 × 317` with 1 px fallback border): compact status header, quiet horizontal hero with 56 px ring and current app line, higher-contrast empty-state ring track, steady 3-row Top apps list with real icons and bars, and sleek 32 px `Dashboard` / `Pause` actions.
- Removed the harsh white inner lip and Gaussian halo from `_glass_surface`; replaced with a quiet hairline edge (`border_alpha=24` / `20`) and softened glass palette tokens.
- Updated `winapi.enable_rounded_corners` to accept a theme-matched `border_color` (or `DWMWA_COLOR_NONE` for glass) instead of Windows' default bright rim.
- Enriched `fetch_widget_summary()` in `wellbeing/__main__.py` to resolve `current_app_icon` safely only when `not paused` and `status == "active"`.
- Added `widget_layout` (`"minimal" | "compact" | "detailed"`) in `wellbeing/config.py` while keeping `widget_compact` synced for rollback and preserving existing 1.8 `config.json` preferences on upgrade (`widget_compact: false` → `"detailed"`, `true` → `"compact"`).
- Added a `Layout` submenu (`Minimal`, `Compact`, `Detailed`) to the widget context menu.
- Verified privacy states (`paused`, `idle`/`Away`, `locked`/`Locked`, `excluded`/`Excluded`, `offline`/`Offline`, `error`/`Unavailable`) never display the previous app name or icon.

### Files modified
- `wellbeing/widget.py`
- `wellbeing/winapi.py`
- `wellbeing/config.py`
- `wellbeing/__main__.py`
- `tests/test_widget_layout.py`

### Visual evidence (synthetic data)
- Captured via Win32 `PrintWindow` from real Tk windows across Dark, Light, Glass, Eclipse, Studio, empty, paused, away, long-name/10h+, missing-icon, and 125% / 150% / 175% DPI scaling:
  - Scratch sheets: `widgets_dark.png`, `widgets_light.png`, `widgets_dpi.png` (in session scratch folder `widget_renders/`).
- Verified visually and iterated once to fix empty-state hero ring track contrast and Minimal status-dot vertical alignment.

### Known limitations
- `PrintWindow` renders raw rectangular client buffers when `clip_widget_corners` is not applied in the offline harness; live rounded clipping on glass is covered by `test_glass_region_and_controls_after_expanding`.
- Physical mixed-DPI drag testing across two real monitors with different scaling factors still requires manual hardware verification.

---

## Phone App Integration Removal (User Request Item 8)

### Changes implemented
- Removed Windows-side phone/Android companion integration:
  - Deleted `wellbeing/companion.py` and `tests/test_companion.py`.
  - Removed `Companion`, `snapshot`, `companion_path`, and `POST /api/companion` from `wellbeing/server.py` and `wellbeing/__main__.py`.
  - Removed `#companion-settings` from `wellbeing/web/index.html` and companion handlers from `wellbeing/web/app.js`.
  - Removed companion self-test import/check from `packaging/bootstrap.py` and `Companion.start` patch from `tests/product_preview.py`.
  - Removed the `android` job from `.github/workflows/checks.yml`.
  - Removed Android companion sections and copy from `README.md`, `PRIVACY.md`, `START-HERE.txt`, `docs/index.html`, and `docs/EVALUATION.md`.

### Cleaned up for v1.9
- Deleted the unused `android/` directory and unreferenced `docs/images/android-*.{png,gif}`, `dashboard-tour.gif`, and legacy `widget-*.png` assets.
- Refreshed `docs/images/dashboard-*.png` and `docs/images/themes.png` with v1.9 synthetic-data renders.
- Removed unused `render_vector_icon` branches (`grid`, `expand`, `halo_dot`) and unused `border`/`border_w` parameters from `render_pill_button` in `wellbeing/widget.py`.
- Removed `build/`, `__pycache__/`, and stale `dist/` artifacts (leaving only any currently running locked executable untouched; gitignored).

---

## Sprint 2 — Layered Insights Information Architecture

### Changes implemented
- Rebuilt `#insights` dialog in `wellbeing/web/index.html`, `wellbeing/web/app.css`, and `wellbeing/web/app.js` using progressive disclosure:
  - **Layer 1 (`overview`)**: single headline + at most 2 supporting rows (total ≤ 3 observations), rolling 30-day heatmap preview, and 4 navigation cards (`Trends`, `Activity`, `Breakdown`, `Calendar`). Fits inside a `1366 × 768` viewport with no scrolling.
  - **Layer 2 (`trends`, `activity`, `breakdown`, `calendar`)**: focused views with `← Insights` Back button restoring previous layer and keyboard focus.
    - `Trends`: daily bars with optional previous-period comparison (falls back to last 7 days when launched from `Today`/`Yesterday`).
    - `Activity`: hourly distribution across the active range with clickable peak callout and hour drill-down into `#inspect`.
    - `Breakdown`: tabbed `Apps`, `Websites`, and `Categories` ranked list with badge/bar grid alignment.
    - `Calendar`: Month grid and GitHub-inspired Year heatmap, recap, and export shortcut.
  - **Layer 3**: existing `#inspect`, `#timeline`, and `#recap` dialogs. Added `"Hide app and site names"` privacy toggle to `#recap`, and kept monthly recap strictly fetched from `range=month` independently of the active Insights range.
- Added matched-cutoff `comparison` (single SQL query) for `today` (vs yesterday through same local clock time) and `yesterday` (vs full preceding day) plus server-authoritative `today` date on `/api/summary`. Kept the main dashboard overview uncluttered by displaying `#comparison-summary` only for `week` and `month`.
- Handled empty periods (`"No activity recorded for this period"`), failed requests (explicit error + `Retry`, never rendered as zero), `Escape` closing only the topmost layer (popping Layer 2 back to Layer 1 before closing `#insights`), and `AbortController` request cancellation across `load()`, `loadInsights()`, `loadPreviewHeatmap()`, and `loadCalendar()`.
- Triggered `refreshOpenInsights()` after single-session deletion, range deletion, backup restore, history wipe, and local midnight rollover.

### Files modified
- `wellbeing/storage.py`
- `wellbeing/web/index.html`
- `wellbeing/web/app.css`
- `wellbeing/web/app.js`

---

## Sprint 3 — Bounded Calendar API & Activity Heatmap

### Changes implemented
- Extracted civil-day bucketing `bucket_by_day` and `calendar_totals` in `wellbeing/storage.py`:
  - Clips overlapping sessions to requested bounds and advances local civil dates (never adds 86,400 s).
  - Uses a single bounded `SELECT start,end FROM sessions WHERE end>? AND start<? AND end>start` snapshot on `store.reader()`.
  - Guarded hourly DST fall-back loops in `_summarize` against non-advancing repeated timestamps.
  - Returns `null` for absent evidence (does not invent confirmed-zero days).
- Added read-only `GET /api/calendar?from=YYYY-MM-DD&to=YYYY-MM-DD` in `wellbeing/server.py`:
  - Strict `YYYY-MM-DD` validation, rejects missing/duplicate/malformed/reversed/>366-day spans with HTTP 400.
  - Behind existing `Host` validation, CSP, `no-store`, `nosniff`, and `Referrer-Policy: no-referrer`.
  - Returns only `{today, from, to, days: [{date, seconds}]}` — no app names, window titles, domains, or raw sessions.
- Implemented all three heatmap views in `wellbeing/web/app.js` and `wellbeing/web/app.css`:
  - Rolling 30-day preview (2 rows of 15 on desktop, 10-column wrap on narrow screens, endpoints labeled).
  - Dedicated Sunday-first Month calendar with Previous / Next / Today navigation.
  - GitHub-inspired Sunday-first Year heatmap supporting 52–54 week columns (including leap years such as 2000), clickable month labels to zoom into Month view, narrow-screen quarter reflow, and an accessible `Show as list` alternative.
  - Fixed five-level scale (`<1h`, `1h–<3h`, `3h–<5h`, `5h–<8h`, `8h+`), hollow dashed cells for `null`, disabled blank future cells, today ring, independent selection/focus outline, single Tab stop with roving arrow-key navigation, `Home`/`End`, and `Enter` to open the daily timeline.
- Added `tests/test_calendar.py` covering the `23:50–00:20` midnight fixture (+40 m, delete extra, delete spanning), exact-midnight end boundary, leap day (`2028-02-29`), year boundary, 54-column year (`2000`), prune/restore consistency, HTTP validation, Host checks, and payload privacy.

### Files modified / created
- `wellbeing/storage.py`
- `wellbeing/server.py`
- `tests/test_calendar.py`

---

## Sprint 4 & Sprint 5 — Design System, Themes & Dashboard Refinement

### Changes implemented
- Added semantic CSS tokens in `wellbeing/web/app.css` for `--accent-ink`, `--heat-1`..`--heat-5`, `--heat-empty-line`, `--tooltip-bg`, `--tooltip-ink`, and custom subtle scrollbars.
- Dynamically calculated WCAG luminance contrast in `setupDashboardThemes()` so `--accent-ink` and `--heat-1`..`--heat-5` stay legible across all 8 palettes (including Eclipse's citrus lime accent on near-black surface).
- Added explicit **Match widget theme** button (`#match-widget-theme`) in the Dashboard themes dialog using the validated `POST /api/widget-themes` endpoint; background tabs never auto-sync the widget theme.
- Refined light-mode `--heat-4` (`84%` accent mix) for stronger text contrast and kept transitions ≤ 140 ms with `@media (prefers-reduced-motion: reduce)` disabling all transitions.
- Verified zero horizontal or vertical scroll on the main dashboard across `1280×800`, `1366×768`, `1366×648`, `1536×864`, `1920×1080`, `1920×1200`, and `2560×1440` with all 8 themes.
- Fixed grid alignment bug caught during visual QA in `insights-breakdown.png` (`.subview-list .row:has(.badge)`), and widened Year heatmap cells from 12 px to 13 px to balance dialog spacing.

### Visual evidence (`build/preview/`, synthetic data)
- `dashboard-light.png`, `dashboard-dark.png`, `dashboard-blossom.png`, `dashboard-lagoon.png`, `dashboard-studio.png`, `dashboard-midnight.png`, `dashboard-eclipse.png`, `dashboard-ember.png`, `dashboard-1366x648.png`, `themes.png`
- `insights-overview-light.png`, `insights-overview-eclipse.png`, `insights-trends.png`, `insights-activity.png`, `insights-breakdown.png`
- `calendar-month-light.png`, `calendar-month-eclipse.png`, `calendar-year-light.png`, `calendar-year-eclipse.png`

---

## Sprint 6 — Code Audit, Performance Benchmark & Verification

### Audit findings
- AST import audit across all `wellbeing/*.py` modules found **0 unused imports**.
- `py_compile` passed across all 13 Python modules in `wellbeing/`.
- Eliminated redundant triple SQL query inside `storage.summary()` for `today`/`yesterday` (now uses 1 bounded query per call).
- Added `AbortController` request cancellation to dashboard and Insights fetches to prevent stale overwrites.

### 100,000-session benchmark (`tests.load_smoke`)
- Machine: `Windows-11-10.0.26300-SP0 | Python 3.14.5`
- 30-day calendar (`GET /api/calendar`, 30 warm runs): cold `237.2 ms` | warm p50 `184.7 ms` | **p95 `256.8 ms`** | max `276.0 ms` (target `< 500 ms`)
- 1-year calendar (`GET /api/calendar`, 30 warm runs): cold `549.8 ms` | warm p50 `373.0 ms` | **p95 `502.2 ms`** | max `551.2 ms` (target `< 1500 ms`)
- Concurrent DB writes (mixed load): **p95 `12.1 ms`** | max `12.3 ms` (target `< 100 ms`)
- Concurrent DB writes (during annual calendar reads): **p95 `7.2 ms`** | max `7.2 ms`
- Export CSV (100,000 rows): `4.58 s` | Slowest summary (mixed load): `6.02 s`
- `PRAGMA quick_check`: `ok`
- No calendar caching layer was added because raw bounded queries already beat targets by 2–3× with zero invalidation risk.

### Test results (all passing)
- `.venv\Scripts\python.exe -m unittest discover -s tests -t .` → **67 tests passed** in `30.478 s`
- `.venv\Scripts\python.exe -m tests.windows_smoke` → **Tray and Dashboard quit + HTTP cycles passed**
- `python -m tests.product_preview` → **exit 0** (all 8 themes, resolution matrix, Insights, Month/Year Calendar, keyboard nav, Escape layering)
- `python -m tests.ui_smoke` → **Chrome dashboard smoke test passed**
- `python -m tests.popup_smoke` → **Chrome popup fixtures passed (11 checks)**
- `node --check wellbeing/web/app.js`, `extension/background.js`, `extension/popup.js` → **exit 0**
- `node tests/extension_test.js` → **Extension payload, privacy and favicon checks passed**

### Remaining tasks before v2.0 release
- Manual clean-account Windows 10/11 install, upgrade from 1.8.0, startup entry, real Chromium extension + Incognito/InPrivate, and physical mixed-DPI dual-monitor widget dragging tests.
- Voluntary 5-person usability test using synthetic data (no telemetry).
- Code signing, third-party notice inventory, license selection, and Daybloom trademark clearance.
- Note: `packaging/verify.py` and `release.bat` were intentionally NOT run during source cleanup.
