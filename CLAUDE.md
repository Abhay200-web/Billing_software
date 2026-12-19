# CLAUDE.md: rules for this project

Read this file first. Then read `docs/TRACKER.md` and `docs/SRS.md`. The business rules and the list of tasks come from those two files, not from memory or guesswork.

`docs/TEAM_RULES.md` is the short list of what both developers must do and must not do so nothing breaks. Read it too.

`AGENTS.md` holds the same rules for Codex, which Aby uses. Its sections 4 to 8 (what already exists, how to add a table, decisions already made, what not to build, handoffs) apply to you too. When a rule, a shared helper, or a decision changes, update `CLAUDE.md` and `AGENTS.md` in the same commit.

`docs/HANDOFF.md` holds dated news and to-dos between the two developers. Read the section for the current developer at the start of a session. Whenever a branch creates something the other developer must know (a new shared file, a migration, a call to add, a fix, a task now unblocked), add an entry for them in that file, in the same branch.

A question for the other developer goes in the "Questions and answers" section of `docs/HANDOFF.md`, never only in chat. When an answer arrives, write it on that question's **Answer** line with the date. Never guess an answer.

## What this project is

A Windows desktop billing and stock system for a pharmacy and surgical distributor. It rebuilds a VB6 + Access application (`Pharmacy.exe`) in Python 3.11, PySide6, and SQLite. Two developers work on it: **Abhay** (Developer 1) and **Aby** (Developer 2). The person you are working with is one of them. Ask which one if it is not clear, and only work on that person's tasks.

## Stack (do not change without a decision in SRS section 11.1)

- Python 3.11, 64-bit
- UI: PySide6 (Qt). Only in `pharmacy/ui/`.
- Database: SQLite through SQLAlchemy 2.x. Migrations with Alembic.
- PDF: ReportLab. Excel: openpyxl. CSV: standard library `csv`.
- Google Drive: google-api-python-client, google-auth-oauthlib, keyring for token storage, cryptography for backup encryption.
- Legacy data (migration only): pyodbc with the Microsoft Access driver, read only.
- Tests: pytest. Lint and format: ruff.

## Hard rules

WP04-B1 customer APIs: `pharmacy/services/masters/customers.py` supplies `CustomerDetails`, create/update/delete/search, `customer_for_code`, and `customer_warnings`. Customer code stays fixed; a missing or incorrectly sized GSTIN is saved with a warning. Opening balances and credit/release enforcement remain separate work. `parties.py` supplies the approved basic create/search functions for route, salesman and doctor lookup records. `CodeNameMaster` now accepts optional code/name lengths and highest-code settings; existing category/content/store defaults are unchanged.

WP04-B2: `suppliers.py` (`SupplierDetails`, create/update/delete/search, `supplier_warnings`), `accounts.py` (banks and accounts are one list; no repeated code or name) and `parties.py` (salesman with `area`, and doctor) in `pharmacy/services/masters/` supply these masters. Delete is refused while a record is used.

Receipts (WP09-B1): `pharmacy/services/receipts/receipts.py` supplies `save_receipt`, `cancel_receipt`, `unpaid_bills` and `amount_owed`. A receipt pays the oldest bills first and is never more than the amount owed; a cheque or DD counts as paid when entered; bank charges are only noted. Read what a customer owes from here. Leave cancelled receipts out of every total.

SMS modem (WP15-B1): `pharmacy/services/integrations/gsm_modem.py` supplies `GsmModemSender` (the `SmsSender` for `sms.send_waiting`; plain `AT+CMGS` text mode, texts up to 160 plain characters) and `modem_sender(session)`, which reads the `sms_port` (for example `COM3`) and `sms_baud` (9600) settings. It has only been tested with a fake port: the shop's modem is not chosen yet (D9), so check it on the real modem. Send on a worker, not the screen thread.

Receipt SMS (WP15-B1): with the `sms_receipts` setting on (off by default), `save_receipt` queues a text to the customer's phone in the receipt's own transaction, and `cancel_receipt` removes it if unsent. A missing or unusable number queues nothing. Do not queue receipt messages anywhere else. No real `SmsSender` exists yet (D9).

Cheques (WP09-B2): `pharmacy/services/receipts/cheques.py` supplies `cheques` (waiting cheques and DDs by cheque date; `include_cleared` shows all) and `set_cleared_date` (`None` undoes it). Use these for the bank reconciliation screen too (WP13-B3): `set_cleared_dates(session, user, {receipt_id: date or None})` saves every changed row at once, or none. `mode_totals` in `receipts.py` gives the money received by cash, cheque and DD for a date range.

Money owed (WP09-B3): `pharmacy/services/receipts/outstanding.py` supplies `outstanding` (per customer, split by bill age: up to 35, 36-60, 61-90, over 90 days), `customer_ledger` and `receipt_register`. Use these for screens and reports. Credit and debit notes and opening balances are not in them yet; whoever builds those adds them here.

Supplier payment report (WP09-B3): `pharmacy/reports/payments.py` supplies `payment_table(session, date_from, date_to, supplier_id=None)`, a `Table` of the payments by date with the purchases each one paid, a total per supplier and a grand total. Cancelled payments are left out. Supplier debit notes are not payments and are not in it.

Releases (WP09-B4): `pharmacy/services/receipts/release.py` supplies `overdue_since`, `release_customer`, `withdraw_release` (administrator only) and `release_list`. Billing warns, and never blocks, when a customer has a credit bill unpaid for `customers.credit_days` or more (0: no limit). A release skips that warning once. Set `released` only through `release.py`; `CustomerDetails` no longer has it.

Sales reports (WP11-B1): `pharmacy/reports/sales.py` supplies `SalesFilter`, `sales_lines`, `sales_bills`, `total_by`, `add_up` and `add_up_bills`. Build every sales report on these: `sales_lines` for what was sold, `sales_bills` (net amounts) for cash and credit, ledgers, register and customer-wise. A "region" is the bill's route. Cancelled bills are left out; the existing reports do not subtract returns; use `net_sales` in `reports/sales_returns.py` for sales less returns. A bill's discount and rounding are not in line totals. Less-margin sales are `SalesFilter(low_margin=True)`: products with `Product.low_margin` ticked (`ProductDetails.low_margin`).

Sales return reports (WP11-B2): `pharmacy/reports/sales_returns.py` supplies `sales_returns` (active returns by return date; customer, salesman, route and cash or credit are the bill's), `add_up_returns`, `notewise_table`, `register_table`, `ledger_table` and `net_sales` (bills' net, returns' net). Cancelled returns are left out. GST is in a return only when the whole bill came back, so these totals are not the GST to claim back; the accountant has not confirmed that rule (shop list question 27).

Wise reports (WP11-B3): `pharmacy/reports/wise.py` supplies `billed_items(session, filter)`, `wise_lines(session, filter, levels)` (the old "More reports": sold lines grouped by any of salesman, route, customer, company, product, each group totalled) and `wise_bills(session, filter, levels)` ("Summary reports": bills grouped by salesman, route, customer). All return a `Table`. `SalesFilter` also takes `product_id`, `division_id` and `batch_no` (lines only; `sales_bills` refuses them). The report in `frmrptpurret` (Q14) is the billwise sales report. Credit-note adjusted bills wait for WP08.

Tax registers (WP13-B4): `pharmacy/reports/tax.py` supplies `bought_lines`, `gst_percent` and `add_up_tax`; group with `total_by` from `reports/sales.py`. The sales tax register is `sales_bills`. An IGST purchase line's rate is its IGST rate. Other charges and rounding are in no line; returns are not subtracted yet.

Excel and CSV (WP15-B3): write every exported table with `write_table(path, Table(headers, rows))` in `pharmacy/reports/export.py`. `pharmacy/reports/uploads.py` supplies `stock_register` (quantities from the stock history), `customer_sales`, `company_customer_sales` (with supplier invoices) and `write_uploads` (to `<export folder>/upload/<FTP folder>`). E-Return is not built (Q3).

OrderPro (WP15-B4): `pharmacy/reports/orderpro.py` supplies `write_orderpro_files(session, today)` (`PendingBills.CSV`, `CustomerDatas.CSV`, `ProductDatas.CSV`), written to the `orderpro_folder` setting.

Accounts transfer (WP13-B1): `pharmacy/services/accounts/transfer.py` supplies `transfer_accounts(session, user, up_to)` and `last_transfer_date`; `pharmacy/reports/accounts.py` supplies `transfer_table` and `write_transfer` (CSV: date, account code, debit, credit, narration; two rows per entry). Each `LedgerEntry` moves one amount from a debit code to a credit code, so debits equal credits. Ledger codes are the `ledger_*` settings (the old program's numbers; the CGST, SGST and IGST paid accounts start empty and must be set). A bill, receipt, purchase or cash day is posted once; cancelled documents are left out; a customer's ledger code is its customer code and a supplier's is `ledger_supplier_prefix` plus its code. Sales and purchase returns are not posted yet. The transfer check (WP13-B2) and daybook read `LedgerEntry`.

Day book and transfer check (WP13-B2): `pharmacy/reports/daybook.py` supplies `daybook(session, day)` (cash sales as one total, cash receipts and cash paid to suppliers; opening is the `cash_opening_balance` setting plus all earlier days) and `daybook_table`; `pharmacy/reports/accounts.py` supplies `transfer_check` (each day's bills against the posted entries; `differs` marks a mismatch) and `transfer_check_table`. Cash purchases have no flag in the new program: cash paid to suppliers (`SupplierPayment`, mode cash) takes their place. The old acknowledgment-collection lines are not built.

Viva (WP13-B5): `pharmacy/reports/viva.py` supplies `viva_lines(session, day)` and `write_viva_file(session, day)`: for the company in the `viva_company_id` setting, each product's paid pieces bought, pieces sold (less sales returns) and stock at the end of the day, worked out from the stock history (the old `T1`/`T2` columns are not copied). The file is `DDMMYYYY.TXT` in the `viva_folder` setting, in the old `code|name|bought|sold|stock` layout. A sales return is taken off the pieces sold (and put back in stock) on the day it is dated.

Search (WP07-B4): `pharmacy/services/billing/search.py` supplies `search_items`, `item_batches` (with the supplier), `search_bills`, `search_receipts` and `bill_payments`. `dummy_bill` in `billing/bills.py` works out a training bill and saves nothing; anything that prints it must mark it **NOT A BILL** and give it no bill number.

Bill print data (WP07-B5): `pharmacy/services/billing/printing.py` supplies `bill_print_data` and `dummy_print_data`. Every printed bill, copy or screen preview reads from these. The amount in words comes from `rupees_in_words` in `pharmacy/common/rupees.py` (WP16-B2); it returns the whole phrase, `Rupees ... and ... Paise Only`, so callers add nothing; `BillPrintData.amount_in_words` holds it, worked out from the net amount. There is no bill format screen (D21): bills print on A4 from one fixed layout built from the shop details in Settings.

Numbering (D19, WP02-B2): call `next_number(session, CounterName.BILL, document_date)` from `pharmacy/services/numbering.py` for cash and credit bills. Other documents use separate `CounterName` values. Call inside the document's `unit_of_work`; the helper never commits or logs a document. Counters are keyed by financial-year start year (April-March) and series, start at 1, and never decrement. Cancelled committed numbers remain issued. Include financial year in document uniqueness and references. If a database write conflict occurs, roll back and retry the whole document transaction, not just numbering. Client/accountant confirmation remains pending.

WP02-B1 (settings), decision D18: `pharmacy/config.py` remembers the chosen data folder in `%LOCALAPPDATA%/Billing Software/config.json`, outside the database. Use `load_data_folder()` and `save_data_folder()` before opening the database. `suggest_data_folder()` honours the saved path; `BILLING_DATA_DIR` takes priority. Changing the saved path does not move an open database. `pharmacy/services/settings.py` provides typed getters and `update_settings()`; `data_folder` describes the open database and is read-only there.

1. **Money is stored in rupees, not paise (decision D15).** Use `Decimal` in Python and `Numeric(12, 2)` in the database: `125.50` means Rs 125.50. Never use `float` for money, never store whole paise, and never name a column `_paise`. Round to 2 decimals before saving, only through `pharmacy/common/money.py`. Add up and compare calculated totals in Python, not in SQL, because SQLite does decimal sums as floats. A bill total must equal the legacy total to the paisa.
2. **No business rules in the UI.** The UI calls services. Services hold the rules.
3. **No SQL strings.** Use SQLAlchemy ORM or Core expressions with bound parameters.
4. **No hardcoded paths.** Paths come from Settings. Never write `D:\`, `E:\`, `C:\` or a user's name into code.
5. **The legacy folder is read only.** Never edit, move, or delete anything under `REDIS\`. Never copy legacy code into `pharmacy/`. Read legacy code only to understand behaviour.
6. **Never open a legacy `.MDB` for writing.** Always `READONLY=True`, and use copies.
7. **Client data never goes into git.** No `.mdb`, real bills, real customer names, real GSTINs, passwords, tokens, or `credentials.json`. Golden fixtures in `tests/golden/` must be anonymised first.
8. **Every business rule has a test.** Write the test in the same commit as the rule.
9. **Google calls never run in tests.** Use the fake client in `tests/backup/`.
10. **Logging of key actions.** Any service that saves or cancels a business document writes an activity log row (`services/security/activity.py`).

WP06-B1 purchase APIs: `pharmacy/services/purchase/entry.py` supplies `PurchaseItem`, `PurchaseRequest`, `preview_purchase`, `save_purchase`, `purchase_for_id`, `search_purchases` and `suggested_tax_mode`. `save_purchase` commits the purchase, separate batches, stock, latest prices and activity log together. Purchase arithmetic lives in `services/purchase/calculator.py` and follows HANDOFF B12; tax-exclusive rates and the Rs 1.00 adjustment limit remain provisional as recorded there. Aby selected the separate `CounterName.PURCHASE` series on 2026-12-13; it uses the entry date's financial year. Read historical prices and tax amounts from `PurchaseLine`, never recalculate them from the batch or tax master. Supplier payments remain a separate task.

WP06-B2 purchase changes: `request_for_purchase()` reconstructs edits from saved line snapshots. `edit_purchase()` and `cancel_purchase()` own their transaction and stock reversal; never change purchase stock directly. Edits retain the number and financial year; only same-year entry-date changes are allowed. Cancelled purchases remain stored; leave `Purchase.is_cancelled` rows out of purchase totals. Default `search_purchases()` excludes them; `include_cancelled=True` is for explicit lookup. Supplier invoice identity is supplier, normalized invoice number and calendar invoice year, excluding cancelled records. Free-only lines leave latest prices unchanged. Expired stock raises `ConfirmationNeeded`; retry with `confirmed=True` only after user confirmation.

WP06-B3 purchase-return APIs: `pharmacy/services/purchase/returns.py` supplies `ReturnItem`, `ReturnRequest`, `ReturnAmounts`, `preview_return`, `save_return`, `cancel_return`, `return_for_id` and `search_returns`. Every return links to an active purchase and its saved lines; preview and save refuse dates before the purchase's entry date or after today (optional keyword-only `today` for a fixed shop date) and quantities above the remaining paid/free quantities or current batch stock. `save_return` and `cancel_return` own their `unit_of_work`, stock posting and activity log; never change return stock directly. `CounterName.PURCHASE_RETURN` numbers by the return date's financial year, and cancelled numbers remain issued. Active returns block purchase edit/cancel. Default search excludes cancelled returns; historical batch, price and tax data comes from the saved return line. New return `net`/line `total` is the after-discount product value, with allocated GST stored separately for reference; accountant confirmation of that treatment remains pending in `docs/HANDOFF.md`.

WP08-B1 sales-return APIs. `pharmacy/services/returns/sales_returns.py` supplies `ReturnRequest`, `preview_return`, `save_return`, `cancel_return`, `return_for_id` and `search_returns`. Request items are `ReturnQuantity` records from `sales_calculator.py`. Preview and save accept an optional keyword-only `today` for a fixed shop date and default to the local system date. Both refuse dates before the original bill date or after today. Saving and cancellation own their unit of work, stock posting and activity log. `CounterName.RETURN` issues numbers by the return date's financial year, and cancelled numbers remain issued. Active returns block bill editing and cancellation. Historical batch, expiry, MRP and rate come from saved return lines. Default search excludes cancelled returns. Credit-note settlement is WP08-B3.

WP14-B4 to B7 backups: `pharmacy/services/backup/` supplies `local.create_local_backup` and `restore_local_backup`, `gdrive.connect_drive`, `drive_client`, `backup_to_drive`, `retry_drive_backup`, `delete_old_backups`, `list_drive_backups` and `restore_from_drive`, and `crypto.encrypt_backup`/`decrypt_backup`. Run Drive calls on a worker with its own session. After each successful `backup_to_drive`, call `delete_old_backups`: it removes only marked app-created files above the `drive_backup_retention` setting (12), and nothing before a first successful backup. The 90-day banner comes from `reminder.drive_reminder(session, today)`, which reads the last `succeeded` row of `backup_log`. `restore_from_drive(session, admin, file_id, password)` downloads, checks, decrypts and then calls the local restore, so the caller must close other screens first and restart afterwards. Tests use the fakes in `tests/backup/fakes.py`; never call Google.

WP14-B1 closing: `pharmacy/services/closing/daily.py` supplies `current_billing_date`, `change_billing_date_to_today`, `is_day_closed`, `require_open_day`, `close_sales_day` and `reopen_sales_day(session, administrator, day)`. A reopen is administrator only, removes that day's closure, takes no backup and writes the activity row "Reopen daily sales"; other closed days stay closed.

WP10-B2 company returns and damage: `pharmacy/services/claims/company_returns.py` (`ReturnItem`, `ReturnRequest`, `preview_return`, `save_return`, `cancel_return`, `return_for_id`, `search_returns`, `return_print_data`) and `damage.py` (`DamageItem`, `DamageRequest`, `preview_damage`, `save_damage`, `cancel_damage`, `damage_for_id`, `search_damage`, `damage_print_data`); reports in `pharmacy/reports/company_returns.py`. Both own their unit of work, stock posting (`Reason.COMPANY_RETURN`, `Reason.DAMAGE`) and activity log, take an optional keyword-only `today`, refuse dates before the batch's entry date or after today, and use `CounterName.COMPANY_RETURN` and `CounterName.DAMAGE`. A company return is value and stock only: no supplier dues, no debit note. An active return that uses a claim line blocks claim edit and cancel. To change one, cancel and enter it again. Rules are Abhay's B26 answers, marked `# ASSUMPTION B26`.

WP12-B1 stock reports: `pharmacy/reports/stock.py` supplies `register_table` (the WP15-B3 register for one company or all, with a total row), `closing_register(session, day)`, `stock_ledger(session, product_id, date_from, date_to)` (running balance), `stock_and_sales_status` (the monthly closing figures beside stock now) and `division_valuation`. Quantities for any past day come from the stock history; values use the product's latest purchase rate, as the old register did. Company returns show under "Other" in the register. Not yet compared with the old program's totals (HANDOFF B29).

WP12-B2 batch and expiry reports: `pharmacy/reports/batches.py` supplies `batch_details`, `productwise_batchwise`, `expiry_report(session, today)` (levels Expired, Urgent, Short from the `urgent_expiry_days` and `expiry_warning_days` settings, the same test as `allocate`), `expiry_level`, `non_moving` (no sale in the period; assumption, HANDOFF B30), `zero_stock` and `short_items` (below the reorder level). The zero-stock reset is not built (HANDOFF B30).

Screens (WP01-F1): to add a screen, write its widget under `pharmacy/ui/views/` and add a `Screen(code, title, group, factory)` to `SCREENS` in `pharmacy/ui/common/screens.py`; the menu and the user access check boxes then show it. The factory gets an `AppContext` (`session_factory`, `user`): open a session for each action and close it. Use `TableScreen` (`ui/common/table_screen.py`, table with buttons below), `FormDialog` (`ui/common/forms.py`) and `run_action`, `confirm` (`ui/common/messages.py`); never call `QMessageBox` in a screen, so tests can replace the messages. `services/database.py` `open_database` creates or upgrades the database at start, copying it first.

List screens and printed lists (WP03-F1): for a master list, subclass `MasterScreen` (`ui/common/master_screen.py`: search, Add, Edit, Delete, Print) and give `title`, `columns`, `load`, `dialog` and `remove`; `ui/views/masters/code_name.py` is the shortest example. Print any list with `list_html` and `preview` in `ui/common/printing.py` (A4, preview first, black text even in dark mode). To find a product on a screen use `ProductPicker`, and for a company drop-down `company_combo`, both in `ui/common/product_picker.py`. A screen holding unsaved details returns True from `unsaved()`, and the main window asks before leaving it.

## Git and task workflow

- Work on a branch named `wp/<nn>-<name>`, for example `wp/01-security`. Never commit to `develop` directly.
- Commit message starts with the task ID: `WP01-B2: add PBKDF2 password hashing`.
- Run `ruff check .`, `ruff format --check .` and `pytest` before every commit. Fix failures. Do not skip tests.
- In the **same commit**, tick **only the finished tasks owned by the current developer** in `docs/TRACKER.md`: change `[ ]` to `[x]`. Never tick the other developer's task, and never tick a task that is not fully done and tested.
- Do not push, merge, or open a PR unless the developer asks. When asked to push, push the branch, not `develop`.
- One task per commit where possible. Keep commits small.

## When asked "what's left?"

1. Find the current developer's name.
2. List their tasks in `docs/TRACKER.md` that are still `[ ]`, in phase order.
3. Check the status of each: does the code exist, do tests exist, do they pass? Report what is done but unticked, and what is not started.
4. Do not tick anything that is not verified.

## When a decision is still open

`docs/DECISIONS.md` lists every decision that is still open, and the tasks each one blocks. Before starting a task, check whether it is blocked. If it is, do not build the blocked part. Build the rest of the task, and say in the commit message and in your reply which part was left out and why.

## When a rule is unclear

1. Look in `docs/SRS.md`. Check the FR, BR, and NFR IDs, and the legacy reference in `docs/legacy-form-inventory.md` and `docs/legacy-feature-documentation.md`.
2. If the question is a client question (SRS section 11.2), use the default assumption written there, and mark the code with a comment: `# ASSUMPTION Q5: warn only; see SRS 11.2`.
3. If the question is an internal decision (SRS section 11.1), do not decide. Ask in chat.
4. Never invent a business rule. If the legacy code and the SRS disagree, say so and ask.

## Legacy reference (for reading, not copying)

- Legacy forms and modules: `docs/legacy-form-inventory.md` maps every form to a WP. The source files are on the dev PC in the legacy folder, not in this repo.
- Legacy table and field names: `docs/legacy-schema.md`.
- Legacy bugs to avoid: `docs/legacy-feature-documentation.md` section 7 (weak password cipher, hardcoded paths, Double money, duplicated logic in forms, SQL by string concatenation).

## Code style

- Type hints on all public functions. Docstrings only where the behaviour is not obvious.
- Names follow the legacy meaning in the SRS, in English. Example: `allocate_batches`, not `FIFO_fn`.
- Keep functions short. A service method is one unit of work: it commits or rolls back as a whole.
- Errors shown to users use `pharmacy/common/errors.py` types and plain-language messages.
- No `print()` in code. Use `logging`.

## Done means

A task is done when: the code is written, its tests exist and pass, `ruff` is clean, the behaviour matches the SRS ID it implements, and the tick is in the same commit. The PR is then reviewed by the other developer. Only after the merge is it done for the team.
