# Local profile reminders

Open **Reminders** from the desktop sidebar. Enter a short label, a future start with a numeric UTC offset such as `2030-01-01 09:00+03:00`, a frequency and the total number of occurrences. Use one occurrence for a one-time reminder. Daily and weekly repeats follow fixed 24-hour or 168-hour intervals. The offset does not change with daylight saving or travel. The editor starts with the computer's current offset.

Choose whether to include this reminder in the sidebar count. The list remains available for silent reminders. Select an entry to read the full label and expiry. Acknowledge clears just the displayed occurrence. Refresh to see a newer one. Pause clears the pending reminder and skips all dates through resume without extending the schedule. Delete removes the schedule and pending notice from the current profile.

The unlocked desktop event loop checks about every 15 seconds. There is no system wake, background service after exit, phone push, sound or external write. Sleeping, locking or closing the app can delay notification. On return only the latest eligible occurrence per reminder appears. Pending entries survive restart and expire 24 hours after the last scheduled occurrence. A dash on the sidebar indicates unavailable storage. A selected row is held until refresh to avoid changing its target.

Labels are inert text stored in the encrypted profile database. Reminders belong to the profile and are independent of chat history. The limit is 100 stored reminders, including completed and expired rows, with 1–365 occurrences per reminder. Remove old entries to free space. This feature does not run reports, research or monitoring.
