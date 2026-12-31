# Daybloom roadmap to 2.0

**Start with [Daybloom v2 execution plan](docs/DAYBLOOM_V2.md).** Its priorities and release gates supersede the estimates below. Keep this page as the broader feature backlog.

## 1.8 preview

The Windows preview includes local icon discovery, the screen-time wheel, eight dashboard themes and an offline comparison page. The widget keeps its own preferences. The next release gate is clean-account testing of upgrades, startup and shutdown at multiple display scales. See the [evaluation guide](docs/EVALUATION.md) for outstanding checks.

The original planning estimates below are for prioritization. Unchecked items include features that still need field verification.

Make screen time easy to understand on Windows. Students, gamers and young professionals should be able to see their day at a glance and explore details when they want them.

## Release plan

| Sprint | Version | Focus | Estimated days |
| --- | --- | --- | ---: |
| 1 | v1.8.0 | Automatic icon discovery | 2–3 |
| 2 | v1.9.0 | Dashboard and insights | 4–5 |
| 3 | v1.9.1 | Widget and browser extensions | 3–4 |
| 4 | v1.9.2 | Privacy and data ownership | 3–5 |
| 5 | v1.9.5 | Reliability and performance | 4–6 |
| 6 | v2.0.0 | Daybloom Wrapped and public launch | 4–7 |

Estimated total is **20–30 development days**, excluding store reviews and code signing. Check off each item after verifying it, including features already present in v1.7.0.

## Product principles

- Keep tracking, storage and analysis on the device. Make no external requests at runtime.
- Require no account or subscription. Include no ads or telemetry.
- Keep tracking passive. Avoid blockers, limits and guilt-inducing notifications.
- Fit the desktop overview on one screen. Reveal details through drill-downs.
- Keep everyday controls simple and put technical settings in Developer Mode.
- Give users control over what gets recorded, retained, exported and deleted.

## Sprint 1 · v1.8.0 · Automatic icon discovery

**Goal —** Recognise unfamiliar apps and sites without sending anyone’s activity history to a third party.

- [ ] Check the local icon cache first. Retry failed lookups after a delay and refresh stale icons when apps change.
- [ ] Add Windows Shell and shortcut icons as fallbacks for executable extraction.
- [ ] Resolve Microsoft Store and UWP package logos.
- [ ] Test games launched through Steam and Epic Games, distinguishing each game from its launcher.
- [ ] Improve browser-cached favicon capture. Skip private tabs and never fetch remote favicon URLs.
- [ ] Build a licensed icon pack covering thousands of brands. Record attribution and bundle it with releases.
- [ ] Match executable aliases and domains locally. Prefer specific services such as Google Drive over parent brands.
- [ ] Generate a consistent gradient monogram when no icon matches.
- [ ] Share cached icons across the dashboard, widget and extension.

**Release check —** Test a documented sample of common apps offline. Measure real icon coverage separately from monogram fallbacks.

## Sprint 2 · v1.9.0 · Dashboard and insights

**Goal —** Answer “Where did my time go?” without scrolling through a long report.

- [ ] Keep total time, top activities and a compact chart on the overview.
- [ ] Open app and website details from the overview. Preserve the selected date when navigating back.
- [ ] Add weekly and monthly comparisons, an interactive timeline and a calendar heatmap in detail views.
- [ ] Refine transitions, loading states and empty states. Respect reduced-motion preferences.
- [ ] Generate insights locally with Python and SQLite. Compare equivalent periods and suppress claims when history is incomplete.
- [ ] Classify activity automatically and remember manual corrections.

Example insights include “You spent 42 minutes less on Instagram than yesterday by this time” and “Gaming accounted for 32% of your week.”

| Category | Examples |
| --- | --- |
| Productivity | VS Code, Excel, Notion |
| Social | Instagram, Discord, WhatsApp |
| Gaming | Valorant, Minecraft, Steam |
| Entertainment | Netflix, YouTube, Spotify |
| Education | Coursera, LeetCode, Google Classroom |
| AI | ChatGPT, Claude, Gemini |
| Other | Unrecognised apps and sites |

**Release check —** Verify the overview fits a laptop browser window and that website time is never counted twice as browser time.

## Sprint 3 · v1.9.1 · Widget and browser extensions

- [ ] Align colours, typography, icons and status labels across all surfaces.
- [ ] Polish detailed and compact widget layouts. Test long names and empty days.
- [ ] Handle mixed-DPI monitors and verify no clipping at 100%, 125%, 150% and 200% scaling.
- [ ] Prototype desktop pinning. Test Win+D and Explorer restarts before enabling it.
- [ ] Add a live total to the tray tooltip, a dynamic tray icon and an optional widget shortcut.
- [ ] Add Firefox support and test private browsing separately from Chromium.
- [ ] Show extension connection status and distinguish reported domains from title-based guesses.
- [ ] Improve background media detection without crediting two apps for the same interval.

## Sprint 4 · v1.9.2 · Privacy and data ownership

- [ ] Let users exclude apps and domains before activity is written to storage.
- [ ] Support single-record deletion, date-range deletion and configurable retention.
- [ ] Export CSV and JSON locally. Honour title and privacy preferences.
- [ ] Add local backup and restore. Validate backups before replacing data.
- [ ] Evaluate optional database encryption, including key recovery and migration.
- [ ] Audit private tabs, cached icons, logs, exports and backups for unintended data retention.
- [ ] Keep privacy controls easy to find and place technical options in Developer Mode.

## Sprint 5 · v1.9.5 · Reliability and performance

- [ ] Verify Windows sign-in startup, single-instance behaviour and crash recovery.
- [ ] Verify Quit from the dashboard, widget and tray releases the port and closes SQLite.
- [ ] Test database migrations, interrupted upgrades and corruption recovery against disposable copies.
- [ ] Cover sleep, hibernation, lock, midnight and clock changes.
- [ ] Profile idle CPU, memory, cold startup and dashboard load on a documented reference machine.
- [ ] Automate dashboard visual regression tests and run the test suite in GitHub Actions.
- [ ] Test clean install, upgrade and uninstall on Windows 10 and 11.

### Performance targets

These are proposed targets. Record measurements before claiming a pass.

| Metric | Target |
| --- | ---: |
| Average background CPU | <0.5% |
| Background RAM | <80 MB |
| Cold startup | <3 seconds |
| Dashboard initial load | <500 ms |
| Common apps displaying real icons | >95% |
| Required external requests | 0 |
| Automated tests | 100+ |

## Sprint 6 · v2.0.0 · Daybloom Wrapped and public launch

**Goal —** A new user can install Daybloom and understand the dashboard in under a minute.

### Daybloom Wrapped

- [ ] Generate a monthly recap locally with favourite apps and websites, gaming hours and screen-time trends.
- [ ] Show the most active day and typical usage hours when enough history exists.
- [ ] Create optional share cards with a privacy preview. Let users hide names and export locally without automatic sharing.

### Distribution

- [ ] Ship a Windows installer and portable EXE. Include the extension folder and setup instructions.
- [ ] Guide first launch and offer an explicit Windows startup choice.
- [ ] Submit the extension to the Chrome Web Store.
- [ ] Prepare a landing page, GitHub README, screenshots, demo and privacy policy.
- [ ] Assess signing costs and sign the executable if a certificate is available.
- [ ] Publish upgrade instructions and a tested rollback procedure.

## Deferred decisions

Live icon APIs and an automatic update checker would introduce external requests. Keep both outside the offline release unless the product rules change. For v2.0, refresh the icon pack at build time and distribute it with each release.
