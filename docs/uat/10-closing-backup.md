# 10 Closing and backup

Rules from the SRS (FR-CLS, FR-BKP, FR-SYS) and decisions D2, D3 and D5. Steps 9 to 14 need the shop's Google account and the Google sign-in file, so they are run last, with the administrator present (WP18-6).

| Step | Do this | Expect | Result |
|---|---|---|---|
| 1 | Open daily closing. | It shows the billing date and offers to change it to today's date. | |
| 2 | Close the day's sales. | The day is closed and a local backup is made automatically. | |
| 3 | Try to save a bill dated on the closed day. | Refused: sales for that day are closed. The bill number is not used up. | |
| 4 | Change the billing date to the next day and save a bill. | It saves. | |
| 5 | Run the monthly closing for a month where a product has opening stock 120, 15 added and 40 sold. | The product's opening stock becomes 95. Last month's opening becomes 120, the month before becomes 100, last month's sales become 40, and the closing date is saved. | |
| 6 | Try to run the monthly closing again for the same month. | Refused. | |
| 7 | Run the year-end for a finished financial year (31 March) into a new folder. | A new data file is made. Opening stock in the new year equals closing stock of the old year. The old file stays readable. The old year's closing cash becomes the new day book's opening cash. **Pending:** Aby's fix for the cash carry-over (HANDOFF 2026-12-19). | |
| 8 | Compact the database. | The check passes before and after. | |
| 9 | Make a local backup. | A file with the date in its name is saved in the backup folder. | |
| 10 | Restore it into an empty test folder. | Restart is needed. The totals (stock, bills, balances) are the same. The old database is kept as a copy. | |
| 11 | Connect Google Drive (administrator). | The browser opens Google sign-in. The software never sees the password. The connection is kept after restart. | |
| 12 | Back up to Google Drive with a password. | A file is uploaded into the PharmacyBackups folder. With no internet you get a plain message, and the local backup is kept. | |
| 13 | Download and restore that Drive backup in a test copy. | The same totals as the original. A wrong password is refused before anything changes. | |
| 14 | Make 14 Drive backups, one after another. | Only the latest 12 stay. Files the program did not create are never deleted. | |
| 15 | Move the date 91 days past the last Drive backup. | The banner says "Last Google Drive backup was on <date>. Back up now?". With no Drive backup yet it says "No Google Drive backup yet. Back up now?". | |
| 16 | Disconnect Google Drive. | The saved connection is removed. Backup to Drive then asks to connect again. | |

**Pending:** the Google sign-in file (D3), and the shop keeping the backup password in their own book (D2).
