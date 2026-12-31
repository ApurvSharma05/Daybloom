# Daybloom v2

**Windows first · 1.8.0 baseline · Proposed delivery plan**

The first screen should answer “Where did my time go?” The second should answer “Is that typical for me?” A specific date, app or hour should always be one deliberate choice away from its parent view.

**The heatmap stays.** Give it a small, permanent home in Insights and a dedicated Calendar where people can explore a whole year. Spend the first sprint making those two views useful before adding another metric.

## What changes for the user

| Surface | First glance | On demand |
| --- | --- | --- |
| Desktop widget | Time, ring, current app | Hover or focus for controls, right-click for preferences |
| Dashboard | Existing wheel, ranked apps, hourly chart | Select an app, website or hour for details |
| Insights | One comparison, up to two supporting facts, last 30 days | Trends, Activity, Breakdown, Calendar |
| Calendar | Month or year with a consistent colour scale | Select a date for its timeline |
| Day | Total, top app and hourly distribution | Expand individual sessions or manage history |

Keep the dashboard and Insights overview within a **1366 × 768 browser viewport** at 100% zoom. Also test a 1366 × 768 Windows display with browser chrome and taskbar visible. On shorter windows collapse secondary charts behind a labelled button. At high zoom allow scrolling before clipping text or hiding controls. Long histories can scroll within their detail views.

## 1. Insights that take five seconds to read

### Default composition

Use one headline, two short supporting rows and one 30-day heatmap. The heatmap is the only chart on this screen. Put four plain navigation links below it. Keep recap, export, long category lists and session history inside their respective destinations.

**Example with synthetic data**

> **42 minutes less than yesterday by 4 PM**
>
> Brave accounted for 38% of your recorded time.  
> Your busiest hour was 11 AM–noon.
>
> **Last 30 days** · Open calendar

| Destination | First question | Primary visual |
| --- | --- | --- |
| Trends | How has my time changed? | Daily bars with an optional previous-period comparison |
| Activity | When do I use my PC? | Hourly distribution with a selectable peak |
| Breakdown | Which apps or sites filled that time? | One ranked list with Apps, Sites and Categories tabs |
| Calendar | What happened on a particular date? | Month grid or year heatmap |

### Rules for trustworthy observations

- [ ] Inherit the dashboard range. Label the rolling heatmap separately. Today compares with yesterday through the same local clock time. Yesterday compares with the preceding full day. Use matched dates and cutoffs for weeks and months.
- [ ] Reuse the existing comparison totals. Never subtract a partial day from a full day. If the previous interval has no usable history, lead with the recorded total and omit the delta. Do not describe unobserved time as an improvement.
- [ ] Compute top-app share from app seconds divided by total recorded seconds. Skip it when the denominator is zero. Website usage overlaps browser time and must never be added to it.
- [ ] For tied peaks, name the earliest as “One of your busiest hours”. For multi-day ranges label the aggregate peak as an hour of day. Hide empty observations instead of filling three slots.
- [ ] With no activity show “No activity recorded for this period” and a Calendar link. If the request fails, keep the range and offer Retry. Never render a network failure as zero.
- [ ] Back restores the original period, tab, selected date, scroll position and keyboard focus. Escape closes only the topmost layer. A late response from a previous range cannot overwrite the current view.

## 2. Make the heatmap worth revisiting

### Three views, one meaning

| View | Layout | Interaction |
| --- | --- | --- |
| Preview | Exactly 30 consecutive local dates ending today, oldest on the left. Wrap to two rows of 15 when needed. Label the endpoints. | Select a date to open Calendar on that day. The Calendar link opens on today. |
| Month | Seven weekday columns, four to six weeks, month and year heading, previous, next and Today controls | Select a date to open the existing timeline. Back restores that date. |
| Year | Week columns and weekday rows, month labels, January through December | Select a day for details or a month label to zoom in. Reflow into quarters on narrow screens. |

Keep Sunday as the first weekday to match 1.8. Do not assume a year always fits 52 or 53 columns. Pad leading and trailing cells without creating clickable dates outside the selected year.

### Visual language

The existing month grid scales colour against its busiest day. That means a single long session can make every other day appear quieter. Use a fixed scale across all three views so a two-hour day has the same meaning in February and December.

| Recorded duration | Appearance | Accessible description |
| --- | --- | --- |
| No records | Hollow cell with a subtle dash | No recorded activity |
| Confirmed zero | Neutral filled cell | Zero minutes recorded |
| Greater than zero, under 1 h | Tint 1 | Exact duration |
| 1 h to under 3 h | Tint 2 | Exact duration |
| 3 h to under 5 h | Tint 3 | Exact duration |
| 5 h to under 8 h | Tint 4 | Exact duration |
| 8 h and above | Tint 5 | Exact duration |
| Future date | Blank, disabled | Future date |

**Data constraint.** The current session store cannot prove that a day with no rows was observed continuously. Ship the hollow state for such dates. Reserve confirmed zero for a future, reliable coverage signal. Do not infer it from an empty database, deleted history, sleep, a paused tracker or a failed request. Adding coverage tracking requires a separate privacy decision.

- [ ] Use five ordered shades of the active theme accent. Include a compact labelled legend. Use a ring for today and an independent outline for focus or selection. Avoid red/green judgments.
- [ ] Hover and focus reveal the full date and recorded duration, including seconds for very short sessions. Mark today as “so far”. No app names or window titles in the preview tooltip.
- [ ] Give the grid one Tab stop. Arrow keys navigate dates according to the layout, Enter opens details, Escape returns. Announce the selected date and total in text. Provide a list alternative for fine-grained year cells.
- [ ] Test leap day, year boundaries, six-row months, a 54-column year such as 2000, daylight-saving transitions, today at midnight, and dates before the first record.

### Local implementation

1. In `wellbeing/storage.py`, extract day bucketing shared with summary calculations. Clip overlapping sessions to the requested interval and split at consecutive local midnights. Advance civil dates instead of adding 86,400 seconds. Match existing overlap and rounding rules.
2. In `wellbeing/server.py`, add a read-only `GET /api/calendar?from=YYYY-MM-DD&to=YYYY-MM-DD`. Both dates are inclusive. Reject malformed, reversed or over-366-day spans with HTTP 400. Apply existing loopback and Host rules. Return local today, requested bounds and daily seconds only. Use null for absent evidence. Derive future cells from local today.
3. Read a single bounded range through the existing reader connection. Avoid one query per day, raw session payloads and loading a year on dashboard startup. First measure the query on the existing synthetic workload. Add a cache only if measurements justify its invalidation complexity.
4. In `wellbeing/web/app.js`, split `renderInsights` into observation selection, calendar rendering and navigation. Replace the forced month request with the selected range. Keep monthly recap data separate so opening a weekly view cannot change the recap period. Reuse `showTimeline` for day details.
5. Refresh visible totals after deletion, pruning, restore and local midnight. Cancel superseded requests. Keep the current view usable if the calendar alone fails.

**Acceptance fixture** — Seed 23:50–00:20 across two dates. Expect 10 minutes on the first and 20 on the second. Add 40 minutes to the second date and verify the one-hour shade everywhere. Delete that extra session and verify all three views return to the lower shade. Delete the remaining session and expect no recorded activity.

## 3. Rebuild the compact widget around the time

The 1.8 screenshot shows three bright circular buttons competing with the total and a sharp rim around the pill. Keep the ring and total visually stable when the controls appear.

| Layout | Starting size in logical pixels | Content |
| --- | --- | --- |
| Minimal | 160 × 56 | Ring, total and status indicator |
| Compact | 280 × 72 | Ring, total, local app icon and truncated app name |
| Detailed | 248 × 312 | Ring, total, status, top three and visible actions |

These are prototype dimensions. Measure actual Tk font bounds and revise before locking them.

- [ ] Start with Compact in `wellbeing/widget.py`. Use one quiet surface, no bright inner rim, 14 px horizontal padding, a 44 px ring and a consistent baseline for hours and minutes. Use native rounding where available and an opaque fallback.
- [ ] Reserve a fixed trailing area for Pause and Open dashboard. Reveal borderless controls on hover or keyboard focus. Keep Resume visible while paused. Move layout changes into the context menu. Keep Quit reachable from both the widget menu and dashboard.
- [ ] Keep drag targets separate from actions. Preserve position, opacity, topmost state and current layout across upgrades. Map the existing compact flag once and keep the old setting readable for rollback.
- [ ] Use the existing local icon cache with a monogram fallback. Replace the app line with Away, Locked, Paused or Offline when appropriate. Never leave the previous app visible during a private or excluded session.
- [ ] Test 0m, 59m, 10h 00m, long names, missing icons and mixed-DPI monitor moves at 100%, 125%, 150% and 175%. Verify no glyph clipping, frame jumps, accidental clicks after drag or off-screen restores.

## 4. Themes and consistency

Keep Mint, Blossom, Lagoon, Studio, Slate, Eclipse, Ember, Midnight and Follow system. Use shared semantic colours for surface, text, muted text, focus, chart series and heatmap levels. Preserve each app's colour assignment when drilling into details.

- [ ] Compare the same synthetic month in all eight themes. Verify increasing heatmap intensity, readable tooltips, distinct selection and focus, and high contrast on Eclipse. Aim for 4.5:1 normal text and 3:1 essential controls.
- [ ] Keep the widget independent by default. If adding Match dashboard, make it an explicit action from the current browser. Apply the validated palette through the existing protected settings path. Background tabs must never fight over the desktop theme.
- [ ] Keep appearance and common controls easy to find. Put diagnostics and advanced tuning in Developer mode. Keep privacy, deletion, startup, pause and quit accessible without Developer mode.
- [ ] Respect reduced motion. Keep transitions under 200 ms and avoid animating the wheel on every refresh.

## 5. Delivery order

| Milestone | Deliverable | Exit gate |
| --- | --- | --- |
| 1.9.0 | Simplified Insights, rolling preview and month drill-down | At most three observations, correct range and Back behavior, no missing days at month boundaries |
| 1.9.1 | Compact widget polish, Minimal mode and DPI fixes | Screenshot matrix passes and controls work with mouse and keyboard |
| 1.9.2 | Year view, keyboard navigation and theme parity | Same date has the same total and shade in every view |
| 1.9.3 | History edits, recap privacy and performance | Restore and deletion tests pass, export preview hides names by choice, no tracker stalls during annual reads |
| 2.0 RC | Clean-account pilot and package verification | Upgrade, startup, extension, quit, relaunch and rollback rehearsed |
| 2.0 | Windows release | Publish verified artifacts, hashes, known limits, privacy notes and upgrade instructions |

Run widget prototyping alongside the calendar data work. Keep the two changes independently testable. If time slips, defer Minimal mode, cross-surface theme matching and recap embellishments first. Preserve the calendar, compact fixes, privacy and data integrity gates.

## 6. Release evidence

**Automated checks**

- [ ] Add storage and HTTP tests for boundaries, malformed dates, absent history and privacy of the calendar payload. Assert that daily totals agree with the existing summary on identical dates.
- [ ] Extend `tests/product_preview.py` with a sparse year, a dense year, first launch and one long outlier. Extend `tests/ui_smoke.py` to cover navigation, cancellation, retry, focus restoration and no overflow.
- [ ] Use `tests/load_smoke.py` with 100,000 synthetic sessions. Record machine specs and 30 warm runs. Proposed targets are p95 below 500 ms for 30 days, below 1.5 s for a year and below 100 ms for concurrent writes. Report cold runs separately. These are targets, not measured results.
- [ ] Run `release.bat` on Windows x64. Confirm the ZIP includes the Chromium extension and installation instructions. Confirm no real database, backups, screenshots of private history or pairing credentials enter the release.

**Human checks**

Ask five volunteers to use synthetic data without coaching. Record task completion and confusion only with consent. Collect no activity history or automatic telemetry.

| Task | Proposed pass condition |
| --- | --- |
| Explain the main observation | At least 4 of 5 within five seconds |
| Find the busiest day last month and open its timeline | At least 4 of 5 within 30 seconds |
| Explain an empty date | At least 4 of 5 recognise that usage is unknown |
| Pause, resume and quit without the tray | All five succeed |

Fix repeated confusion and repeat the failed tasks before release. Keep the pilot results separate from any claims about adoption or revenue.

**Distribution and rollback**

- [ ] Test fresh Windows 10 and 11 accounts and a 1.8 upgrade with a synthetic history. Verify one sign-in entry, a real Chromium extension session, private browsing behavior, widget restoration and immediate port reuse after Quit.
- [ ] Preserve `%LOCALAPPDATA%\Wellbeing`, the existing preference keys and extension protocol. Keep the dashboard on loopback. Calendar, themes and icons must work offline with optional companion sharing disabled.
- [ ] Prefer a read-only calendar change with no schema migration. Rehearse quitting, backing up the data folder, installing the candidate and reopening the same history with 1.8. Block release on data loss, privacy leaks or unresponsive Quit.
- [ ] Resolve signing status, dependency notices, contributor permissions and brand review before commercial distribution. Document any remaining limitations in the [evaluation guide](EVALUATION.md).

## First implementation ticket

Build the midnight fixture, then the bounded daily totals endpoint, then the 30-day preview. Wire one date through to the month and timeline and back. Demonstrate that complete path in Mint and Eclipse before adding the other Insights sections. This validates the hardest data and navigation assumptions with the smallest useful change.
