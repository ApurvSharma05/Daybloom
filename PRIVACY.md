# How Daybloom handles your data

Daybloom records foreground app usage on your Windows PC. Website domains are available when the companion browser extension runs. Window title saving is off on new setups. Titles may include document names or other private text when enabled.

The Windows app stores history locally in SQLite. You can exclude apps and domains, set a retention period, review or delete records, export sessions, and make or restore a history backup. Exports and backups can contain private activity and should be kept somewhere you control. The database and exports are readable by programs that have access to your Windows files.

The dashboard and browser extension communicate with the PC's loopback address. The extension only reports the active tab and does not send the title or domain of a private tab when it can detect private browsing. Browser permission to detect private windows is controlled in the browser's extension settings.

Daybloom has no account, analytics service, or required cloud connection. Recap images are created on your PC. Choose what to include and where to share them.
