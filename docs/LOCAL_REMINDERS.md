# Local profile reminders

Open **Reminders** from the desktop sidebar. Enter a short label, a future start with a numeric UTC offset such as `2030-01-01 09:00+03:00`, a frequency and the total number of occurrences. Use one occurrence for a one-time reminder. Daily and weekly repeats follow fixed 24-hour or 168-hour intervals. The offset does not change with daylight saving or travel. The editor starts with the computer's current offset.

Choose whether to include this reminder in the sidebar count. The list remains available for silent reminders. Select an entry to read the full label and expiry. Acknowledge clears just the displayed occurrence. Refresh to see a newer one. Pause clears the pending reminder and skips all dates through resume without extending the schedule. Delete removes the schedule and pending notice from the current profile.

The unlocked desktop event loop checks about every 15 seconds. There is no system wake, background service after exit, phone push, sound or external write. Sleeping, locking or closing the app can delay notification. On return only the latest eligible occurrence per reminder appears. Pending entries survive restart and expire 24 hours after the last scheduled occurrence. A dash on the sidebar indicates unavailable storage. A selected row is held until refresh to avoid changing its target.

Labels are inert text stored in the encrypted profile database. Reminders belong to the profile and are independent of chat history. The limit is 100 stored reminders, including completed and expired rows, with 1–365 occurrences per reminder. Remove old entries to free space. Research, file monitoring and account monitoring are outside this feature.

## Scheduled counts and change alerts

The **Type** field defaults to a plain reminder. Select **Task and reminder count report** for a snapshot at every scheduled check. Select **Count changes from the second check** to receive a notice only when the counts differ. Choose daily or weekly and at least two occurrences for change alerts. The first check establishes a baseline. Unchanged checks consume an occurrence and leave an unread notice intact. Pausing clears the baseline, so the first check after resuming starts a new comparison.

The three numbers are enabled and disabled scheduled task rules in this profile and unread ordinary reminders, including silent ones. Reports and alerts do not count themselves. Rule content, chat history, files and external services are never queried for this report. A change that leaves totals unchanged is invisible.

Select a row to see the latest stored measurement and its actual timestamp. The list shows the scheduled time of a pending notice. After downtime the app samples current counts once, without inventing historical values. In change mode the measurement time reflects the baseline or last change. Acknowledgment clears the notice. Only the latest snapshot is kept in the encrypted profile until pause, deletion or the first poll after expiry.

## Watch a single file

Choose **Watch file size and modification time**. Set the label, first check, frequency and check budget, then click **Add**. Select one trusted local regular file. Review the path and schedule before confirming. Declining creates no schedule. Directories, symbolic links and Windows reparse points are unsupported. Windows requires a fixed drive. Use local storage only. On other systems mount locality is not verified.

The baseline is captured on confirmation. Each due check compares size and modification time at the same path without opening the file or enumerating folders. A replacement at that path is in scope. Identical size and modification time can hide changes. Checks can miss intermediate changes. An unavailable path may mean a move, permission change or storage problem. Repeated unavailability sends no duplicate notice. A later successful check reports restored access.

The encrypted profile keeps the path, latest signature and event. Pausing stops checks and clears the comparison. The first successful scheduled check after resume establishes a fresh baseline. Delete removes the watch. The first poll after expiry removes path and measurement data. The label remains until deletion. Select the row to see the latest event and observation time. No file content or path is sent to a provider.

## Scheduled literal search

Select **Search inside a local text file**. Set a label and schedule, choose **Add**, pick a trusted local UTF-8 TXT, Markdown or CSV file up to 256 KiB, then enter a literal phrase (1–120 characters). Review the path, phrase, frequency, start and check count before authorizing content reads. Metadata-only watches never grant search permission.

Search compares NFC-normalized, case-folded text line by line. A line counts once. CSV is treated as plain text. There is no regular expression, web query, model call or command execution. Select the row to see the latest check time, matching line count, first ten line numbers and SHA-256 of the checked bytes. Line contents are not stored. The path, phrase, file identity and results reside in the encrypted profile. Pause clears results. Delete or expiry clears the search scope on deletion or the next expiry poll.

Each check uses the original filesystem identity. Editors that replace files on save may require a new approval. Unavailable, oversized, invalid UTF-8, NUL-containing or replaced sources produce an unavailable result, distinct from zero matches. Each poll processes up to four due searches. Additional searches wait for later polls within the expiry window. Use only trusted local folders. Network mount detection on non-Windows systems and filesystem identity reuse are limitations. This is local text search only.

## Backup and restore

File permissions belong to the current installation. New backups preserve file schedule labels, timing and counters, but omit the dedicated file paths, search phrases, file identities, measurements and results. Avoid putting sensitive values in labels. The original schedules continue unchanged. Ordinary reminders and count reports keep their existing settings.

Local and Drive restore also remove file permissions from earlier snapshots. This does not rewrite existing archives. Restored file schedules appear paused. Resume cannot grant file access. Use Add to choose a file and confirm a new schedule, then delete the old entry when no longer needed. This applies to app-managed backups. Raw database copies are outside the restore workflow.

## 2026-12-14 — Direct local reminders

In an unlocked, non-private desktop chat with memory enabled and no attachments, type `ذكّرني بعد ٢٠ دقيقة بشرب الماء` or `Remind me in 20 minutes to drink water`. Use one positive whole number of minutes, hours or days up to 365 days and a single line with a label of 1–300 characters. Arabic singular forms such as `بعد ساعة` work without a number. Use the sidebar to choose a specific start time.

Check the literal label and local date, time and UTC offset before choosing Yes. The countdown starts when the preview opens. A day means 24 elapsed hours. Cancel keeps the draft. Confirming creates one profile reminder with the sidebar count enabled, independent of the conversation and included in profile backups. The desktop handles these explicit commands locally, including invalid attempts with the recognized prefix. Other wording can go to ordinary chat.

## 2026-12-14 — Skipped schedule occurrences

Select a schedule to see how many earlier occurrences the app skipped when processing the latest due occurrence. For example, if three daily checks come due between polls, the app performs one check and adds two to the total. This count survives restart. A zero count is hidden. It excludes paused dates, expired schedules without a final check and checks still waiting for a search slot. Older profiles start counting at upgrade because earlier records cannot distinguish pauses from missed checks.

## 2026-12-14 — Reminder recovery after live restore

After restoring over an open profile, reopen Reminders from the sidebar. The previous list closes and pending confirmations from the old database cannot change the restored schedules. Check the restored due dates and unread notices. Restore returns acknowledgements and paused schedules to their state at backup time. Set up file monitoring and searches again only if still wanted.

The backup excludes temporary database writes named `.yaa-db-*.tmp` at the top level of the data and configuration directories. Restore ignores these entries in older archives. Existing archives are unchanged. Keep them private because an interrupted database write may contain file paths or queries omitted from the normal backup snapshot.

## 2026-12-14 — Installed Windows recovery check

The installed desktop diagnostic `YourAssistantAgent.exe --self-test-reminder-recovery` uses a fresh temporary profile, a generated password and a synthetic file. It creates and restores an encrypted backup, opens it twice and checks that a pending reminder survives while file monitoring remains paused without its path or permission. Exit code 0 means success, 1 indicates failure and 2 indicates extra arguments. Run it as a separate process. It does not validate a personal backup.

## Daily and weekly chat reminders

In an unlocked desktop chat with memory enabled, no attachments and no private session, use a bounded request such as the following.

- ذكّرني كل يوم لمدة ٣ أيام بشرب الماء
- ذكرني كل أسبوع لمدة ٤ أسابيع بالاتصال
- Remind me every day for 3 days to Read
- Remind me every week for 4 weeks to Call

Enter 2 to 365 occurrences. The first reminder is due 24 or 168 hours from the preview. The interval is fixed, so the wall clock time can shift at daylight saving transitions. Check the count, first and last times, offset and literal label before confirming. Choose the sidebar for a different start. Cancelling preserves the draft.

Each command creates one encrypted schedule with a 24-hour grace period after the last occurrence. The usual coalescing, pause and delete controls apply. Delivery requires the application to be open and unlocked. Reminder labels never trigger commands. Explicit malformed requests with the recognized prefix stay local. Other phrasing may go to ordinary chat.

## One-time calendar requests in desktop chat

Use the computer's local clock with 24-hour times. For example, enter one of these lines in an unlocked non-private chat with memory enabled and no attachments.

- ذكّرني غدًا الساعة ١٤:٣٠ بالاتصال
- ذكرني بكرا الساعة ٩:٠٠ بقراءة التقرير
- Remind me today at 18:45 to Read

For a specific date use `Remind me on YYYY-MM-DD at HH:MM to Read` or `ذكرني يوم YYYY-MM-DD الساعة HH:MM بالقراءة`. Choose a future minute within the next 365 calendar days. The app rejects nonexistent or repeated clock times during daylight saving transitions. Choose a different time if the requested minute is ambiguous.

Check the full date, time and UTC offset before saving. If the request resolves differently when you confirm, the draft stays in the composer for another review. A saved reminder keeps the confirmed instant even if the computer later changes time zone. The same unlocked application, backup and expiry rules apply as for relative reminders.
