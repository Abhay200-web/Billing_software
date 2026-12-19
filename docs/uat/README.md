# User acceptance scripts (WP18-1)

These scripts let the shop check, one module at a time, that the new software does what the old one did. The client runs them (SRS section 9, step 5). A script passes only when every step gives the expected result.

**Status: draft (2026-12-19).** The screens are not built yet, so the steps say what to do ("save a credit bill") and not which button to press. Screen names and button names are filled in when the screens exist (Phase 4). The expected figures are worked out by hand and match the automated tests. Where a rule is not confirmed yet, the step says so and lists the shop or accountant question it waits on.

All sample names, numbers and amounts are made up. Use a test copy of the data folder, never the real one.

## The scripts

| # | Script | Covers |
|---|---|---|
| 01 | [Login and users](01-login-and-users.md) | Sign in, lock-out, who can do what |
| 02 | [Products, customers and suppliers](02-masters.md) | Masters, codes, warnings, delete rules |
| 03 | [Purchases](03-purchase.md) | Entry, edit, cancel, return, payment, debit note |
| 04 | [Stock](04-stock.md) | Batches, first-in first-out, stock count, transfer |
| 05 | [Billing](05-billing.md) | Cash and credit bills, rounding, edit, cancel, search, print |
| 06 | [Sales returns](06-sales-returns.md) | Return of goods, cancel a return |
| 07 | [Receipts and money owed](07-receipts.md) | Receipts, cheques, outstanding, release, receipt PDF |
| 08 | [Reports](08-reports.md) | Sales, returns, tax, wise reports, Viva |
| 09 | [Accounts and exports](09-accounts-exports.md) | Transfer file, day book, stock and sales uploads, OrderPro |
| 10 | [Closing and backup](10-closing-backup.md) | Daily and monthly closing, year end, local and Drive backup |

Modules that are not built yet (credit and debit notes, company returns and damage entry, orders, acknowledgment slips, stock reports, screens) get their scripts when they are built.

## How to run a script

1. Start from a fresh test data folder, or the state the script says.
2. Do each step in order. Write **Pass** or **Fail** in the result column, with a note if it fails.
3. If a step fails, do not skip it. Write down what you saw and carry on to the next step if you can.
4. At the end, sign the sheet. A failure is logged with its script and step number (for example "05, step 7") and fixed before go-live (WP18-2). The script is run again after the fix.

## Sign-off sheet (one per script)

| Script | Run on (date) | Run by | Steps passed | Steps failed | Failure notes sent to | Signed (client) |
|---|---|---|---|---|---|---|
| | | | | | | |

## Waiting for answers

Some steps depend on shop or accountant answers (`docs/SHOP_QUESTIONS.md`). Such a step is marked **Pending Q<number>**. Run it with the stated default, and run it again if the answer is different.
