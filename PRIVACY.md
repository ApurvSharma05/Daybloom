# How Wellbeing handles your data

Wellbeing records foreground app usage on your Windows PC. Website domains are available when the companion browser extension runs. Window title saving is off on new setups. Titles may include document names or other private text when enabled.

The Windows app stores history locally in SQLite. You can exclude apps and domains, set a retention period, review or delete records, export sessions, and make or restore a history backup. Exports and backups can contain private activity and should be kept somewhere you control. The database and exports are readable by programs that have access to your Windows files.

The dashboard and browser extension communicate with the PC's loopback address. The extension only reports the active tab and does not send the title or domain of a private tab when it can detect private browsing. Browser permission to detect private windows is controlled in the browser's extension settings.

The optional Android companion is a display for your PC's screen time. When you enable sharing, paired devices on your private network can fetch screen-time totals and up to three app names over an encrypted connection. The pairing credentials stay in your Windows user profile so sharing can resume when Wellbeing starts. Keep pairing files and `%LOCALAPPDATA%\Wellbeing\companion.json` private. Stop sharing on the PC to revoke that pairing and remove the saved credentials. The Android app saves the pairing and latest summary in its private app storage and clears them when you disconnect.

Wellbeing has no account, analytics service, or required cloud connection. Recap images are created on your PC. Choose what to include and where to share them.
