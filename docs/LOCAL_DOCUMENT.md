# Local text to Word

Right-click the desktop conversation and choose **Convert text to Word**. The editor opens empty in an unlocked non-private session with memory enabled. Type or paste up to 20,000 characters. Select **Save unencrypted DOCX** and choose a trusted folder. Cancel the chooser to keep editing. The dialog displays the generated filename and SHA-256 after verified publication.

The converter runs offline. It treats markup and URLs as plain text. Each line becomes a paragraph with direction set by its first strong character. Tabs stay tabs. Formatting, interactive links, tables and macros are outside this converter's scope.

The temporary and final files are unencrypted. Choose a private folder supporting hard links. A crash may leave a staging file. Locking the profile does not remove saved documents. If saving is unconfirmed, check the folder before repeating.

For desktop acceptance, open a sample with Arabic, English, emoji, tabs and blank lines in Word. Check direction, line breaks and content. Compare Get-FileHash output with the displayed digest. Record the app and Word versions with synthetic test data only.
