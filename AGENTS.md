# AGENTS.md: rules for Codex and other AI coding agents

Read this file first, every session. It is for **Codex**, which **Aby (Developer 2)** uses. Abhay (Developer 1) uses Claude, which reads `CLAUDE.md`. Both files hold the same rules, so both tools build the project the same way.

## 0. Who you work for, and what to read

- You are working with **Aby (Developer 2)**. Work **only on tasks marked `Aby`** (or `Both`) in `docs/TRACKER.md`.
- Read, in this order:
  1. this file, then `docs/TEAM_RULES.md` (the short do and do not list for both developers),
  2. `docs/HANDOFF.md`, section **"For Aby"**: news and to-dos from Abhay. Do the open items that belong to the current task, and tell Aby about the rest,
  3. `CLAUDE.md`: every rule there applies to you too. Where it says "Claude", read "you".
  4. `docs/TRACKER.md`: the tasks, and who owns each one,
  5. `docs/DECISIONS.md`: what is decided, what is still open, and which tasks each open item blocks,
  6. `docs/SRS.md`: the requirements (FR-, BR- and NFR- IDs),
  7. `docs/FOLDER_STRUCTURE.md`: where each file goes.
- Business rules come from those files, never from memory or guesswork. If something is not written there, **stop and ask Aby**. Do not invent a rule.

## 1. Never do these

| # | Never | Why |
|---|---|---|
| 1 | Commit or push to `develop` or `main`, or merge anything. Push a branch or open a PR only when Aby asks | Every change goes through a reviewed PR. Abhay reviews Aby's PRs |
| 2 | Work on, edit, or tick a task owned by **Abhay** | Each developer ticks only their own tasks |
| 3 | Tick a task that is not finished and tested | Ticked means: code written, tests pass, ruff clean |
| 4 | Use `float` for money | Money is in **rupees**, as `Decimal` with 2 decimals, not paise (decision D15). Converting and rounding happen only in `pharmacy/common/money.py` (WP02-B3) |
| 5 | Write SQL as text (f-strings, `+`, `%`, `text()` built from input) in app code | Use SQLAlchemy ORM or Core expressions only |
| 6 | Write a fixed path (`C:\`, `D:\`, `E:\`, a user name) in code | Paths come from Settings or `pharmacy/db/engine.py`. A test checks the database code; WP02-B1 adds the check for all of `pharmacy/` |
| 7 | Put business rules in `pharmacy/ui/` | The UI calls services. Services hold the rules. No PySide6 import in `services/` |
| 8 | Edit, move, or delete anything in the legacy folder (`REDIS\`), or copy legacy VB6 code into `pharmacy/` | The legacy folder is read only, for understanding behaviour |
| 9 | Commit client data: `.mdb`, real bills, real names, GSTINs, phone numbers, passwords, tokens, `credentials.json` | Client data never goes into git. Check `git status` before every commit |
| 10 | Use the client's name in code, folders, or file names | The product name is **Billing Software** |
| 11 | Edit a migration that is already merged into `develop` | Add a new migration instead. Merged ones may have run on someone's database |
| 12 | Add, remove, or upgrade a package, or change the stack (Python 3.11, PySide6, SQLite, SQLAlchemy 2, Alembic, pytest, ruff) | That needs a decision by both developers (SRS 11.1) |
| 13 | Change `CLAUDE.md`, `AGENTS.md`, `docs/SRS.md`, or `docs/DECISIONS.md` rules on your own | Both developers agree first |
| 14 | Decide an open item in `docs/DECISIONS.md`, or build the part of a task it blocks | Build the rest, and say what was left out and why |
| 15 | Add `Co-authored-by` lines, or AI tool names, to commits or PRs | Commits are authored by Aby's own git name and email only |
| 16 | Skip, delete, or weaken a failing test to make the build pass | Fix the code, or ask |
| 17 | Use `print()` in app code | Use `logging` |
| 18 | Call Google APIs in tests | Use the fake client in `tests/backup/` |
| 19 | Edit a shared file without Aby first telling Abhay (section 3) | Two people editing a shared file at once causes conflicts |

## 2. Git workflow

1. `git checkout develop` and `git pull` before starting a task.
2. Create a branch: `wp/<nn>-<name>`, for example `wp/02-settings`.
3. Build the task and its tests together. Every business rule has a test, in the same commit.
4. Before every commit, all three must pass. Fix failures; never skip them:
   ```
   ruff check .
   ruff format --check .
   pytest
   ```
5. The commit message starts with the task ID: `WP02-B1: add settings table and reader`.
6. In the **same commit**, tick only Aby's finished task in `docs/TRACKER.md` (`[ ]` to `[x]`).
7. One task per commit where possible. Keep commits small.
8. Push **the branch only**, and only when Aby asks. Aby opens the PR into `develop`. Abhay reviews it.

## 3. Shared files: announce before editing

Only one developer edits these at a time. Before changing one, Aby tells Abhay in chat. Merge the same day.

- `pharmacy/db/engine.py`, `pharmacy/db/base.py`, `alembic/env.py`
- `pharmacy/common/` (every file: `money.py`, `dates.py`, `errors.py`, ...)
- `alembic/versions/` (new migrations: see section 5)
- `tests/conftest.py`
- `pharmacy/ui/app.py`, `pharmacy/ui/main_window.py`, `pharmacy/ui/common/` (Phase 4)

## 4. What already exists: use it, do not rebuild it

WP04-B1 customer APIs: `pharmacy/services/masters/customers.py` supplies `CustomerDetails`, create/update/delete/search, `customer_for_code`, and `customer_warnings`. Customer code stays fixed; a missing or incorrectly sized GSTIN is saved with a warning. Opening balances and credit/release enforcement remain separate work. `parties.py` supplies the approved basic create/search functions for route, salesman and doctor lookup records. `CodeNameMaster` now accepts optional code/name lengths and highest-code settings; existing category/content/store defaults are unchanged.

| Where | What | How to use it |
|---|---|---|
| `pharmacy/db/engine.py` | `create_db_engine(url)`, `make_session_factory(engine)`, `database_url(folder)`, `suggest_data_folder()` | Every SQLite connection gets foreign keys on and WAL mode. Never create an engine any other way |
| `pharmacy/db/engine.py` | Data folder: `Billing Software` on the first local disk that is not the Windows drive (decision D8) | During development, set the environment variable `BILLING_DATA_DIR` to a scratch folder, so `alembic upgrade head` does not create the real data folder |
| `pharmacy/db/base.py` | `Base` (every model inherits it), a fixed constraint naming convention, `LocalDateTime` column type, `local_now()` | Every date-time column uses `LocalDateTime` with `default=local_now`. It is stored as `YYYY-MM-DD HH:MM:SS` shop time (NFR-DAT-03) |
| `pharmacy/db/models/security.py` | `User`, `UserAccess` (WP01-B1) | Reference users by `users.id` |
| `pharmacy/db/models/__init__.py` | Imports every model module | Add your new model module here, or Alembic will not see it |
| `tests/conftest.py` | `engine`, `session`: empty database. `migrated_engine`, `migrated_session`: the real schema, built by running every migration | Model and service tests use `migrated_session` |
| `tests/core/db/test_migrations.py` | Guard tests: one migration head, and the migrations must match the models | If this fails, your model and your migration disagree. Fix them; do not change the test |
| `pyproject.toml` | Ruff setting: `alembic` is the library, not our `alembic/` folder | Do not add other settings without agreement |
| `.github/workflows/ci.yml` | CI (WP00-4): ruff check, ruff format --check and pytest on every PR to `develop`, on Windows | A PR is merged only when its check is green. Never weaken the workflow to make a PR pass |
| `pharmacy/common/errors.py` | `BusinessError` and its types: `InvalidInput`, `NotFound`, `NotAllowed`, `LoginFailed`, `AccountLocked`, `AccountInactive`. Each carries a plain-language `message` | Services raise these for anything the user must see. Add new types here; never create a second errors file |
| `pharmacy/services/security/` | `passwords.py` (hashing), `auth.py` (`login`, `can_open`), `users.py` (user management, `create_first_administrator`) | WP01-T1 builds on `create_first_administrator()`; do not rewrite it |
| Service pattern (`users.py`) | Each service function takes a `Session`, does one unit of work, and commits, or rolls back on any error | Follow the same pattern in every new service |
| `pharmacy/db/unit_of_work.py` | `with unit_of_work(session, on_conflict="..."):` commits on success, rolls back on any error, and turns a database conflict into a plain message | Use it in every service function that changes data. Do not write your own commit and rollback |
| `pharmacy/services/masters/_common.py` | `clean_text()` (trim, capitals, length, required), `clean_number_code()` (a code that is a number, padded with zeros), `next_code()` (suggest the next code), `get_or_not_found()`, `ensure_unused()` (block deleting a record that another table refers to; it finds the foreign keys by itself) | Use them in every master service (WP3 and WP4) |
| `pharmacy/db/models/masters.py` | `Company`, `Division`, `Category`, `Content` (WP03-B2), `Tax` (WP03-B3), `Product` (WP03-B1) | Shared file: customers, suppliers and the other WP4 models go here too. Refer to a record by its `id`, not its code |
| `pharmacy/services/masters/products.py` | `product_for_code()`, `search_products()`, `set_latest_prices(product, ProductPrices(...))`; also create, update and delete (WP03-B1) | Purchase entry calls `set_latest_prices()` before it commits. It refuses more than 2 decimals, so round with `money.py` first |
| `pharmacy/services/stock/allocation.py` | `allocate(session, product, quantity, today, ...)` returns an `Allocation`: the `BatchSlice` list and the `short_expiry` (90 days) and `urgent_expiry` (30 days) flags; both day counts are settings (WP05-B2, BR-02) | Use it wherever stock is sold. It only chooses the batches; posting changes the stock |
| `pharmacy/services/integrations/sms.py` | `queue_sms(session, user, phone, text)`, `send_waiting(session, user, sender)`, `retry_sms(...)`; the list is `SmsMessage` in `pharmacy/db/models/messages.py` (WP15-B1) | Queue every text message here. Never send one directly. `gsm_modem.py` has `modem_sender(session)` (COM port and speed from the `sms_port` and `sms_baud` settings); it is only tested with a fake port until the shop's modem is chosen (D9) |
| `pharmacy/services/startup.py` | `check_data_location()` returns first run, ready or missing, and creates nothing | Call it before `create_db_engine()` at startup. Never create a database when it says missing |
| `pharmacy/services/backup/reminder.py` | `reminder_message(...)` and `backups_to_delete(...)`, the rules of FR-BKP-06 and FR-BKP-08 | Use them from the Drive backup code. They read and delete nothing |
| `pharmacy/services/billing/bills.py` | `save_bill`, `edit_bill` and `cancel_bill` change a bill, its number, stock and audit copy together (WP07-B2, B3); the tables are in `pharmacy/db/models/billing.py` | They commit by themselves. `ConfirmationNeeded` means nothing was saved. Never write bill rows yourself. Leave cancelled bills (`Bill.is_cancelled`) out of every total |
| `pharmacy/services/receipts/receipts.py` | `save_receipt`, `cancel_receipt`, `unpaid_bills`, `amount_owed` (WP09-B1); the tables are in `pharmacy/db/models/receipts.py` | They commit by themselves. Read what a customer owes from here; never work it out again. Leave cancelled receipts (`Receipt.is_cancelled`) out of every total |
| `pharmacy/services/receipts/cheques.py` | `cheques(...)`, `set_cleared_date(...)` and `set_cleared_dates(...)` (WP09-B2, WP13-B3) | Use them for any list of uncleared cheques, and in bank reconciliation: the screen's Save calls `set_cleared_dates` with every changed row; all are saved or none. `mode_totals` in `receipts.py` totals receipts by cash, cheque and DD |
| `pharmacy/services/receipts/outstanding.py` | `outstanding(...)`, `customer_ledger(...)`, `receipt_register(...)` (WP09-B3) | Use them for what customers owe. Add credit and debit notes and opening balances to the ledger here |
| `pharmacy/services/billing/search.py` | `search_items`, `item_batches`, `search_bills`, `search_receipts`, `bill_payments` (WP07-B4) | Use them for search boxes. `dummy_bill` in `billing/bills.py` saves nothing; print it marked NOT A BILL, with no number |
| `pharmacy/services/receipts/release.py` | `overdue_since`, `release_customer`, `withdraw_release`, `release_list` (WP09-B4) | Billing warns about bills unpaid for `customers.credit_days` or more; a release skips it once. Set `released` only here: `CustomerDetails` no longer has it |
| `pharmacy/reports/sales.py` | `SalesFilter`, `sales_lines`, `sales_bills`, `total_by`, `add_up`, `add_up_bills` (WP11-B1, B2) | Build every sales report on these. A region is the bill's route. Returns are not subtracted until WP08. A bill's discount and rounding are not in line totals. Less-margin sales are `low_margin=True`: products ticked `low_margin` |
| `pharmacy/reports/tax.py` | `bought_lines`, `gst_percent`, `add_up_tax` (WP13-B4) | Group with `total_by` from `reports/sales.py`; the sales tax register is `sales_bills`. Other charges and rounding are in no line; returns are not subtracted yet |
| `pharmacy/services/integrations/sms.py` | `add_message_if_mobile`, `drop_waiting` (WP15-B1) | `save_receipt` queues the receipt text when the `sms_receipts` setting is on (off by default) and `cancel_receipt` removes it if unsent. Do not queue receipt messages anywhere else |
| `pharmacy/reports/payments.py` | `payment_table(session, date_from, date_to, supplier_id=None)` (WP09-B3) | Payments made to suppliers, with the purchases each paid, a total per supplier and a grand total. Cancelled payments are left out; supplier debit notes are not in it |
| `pharmacy/reports/export.py`, `pharmacy/reports/uploads.py` | `write_table` (Excel or CSV); `stock_register`, `customer_sales`, `company_customer_sales`, `write_uploads` (WP15-B3) | Export every table with `write_table`. Company files go to the export folder under each FTP folder. E-Return is not built (Q3) |
| `pharmacy/reports/orderpro.py` | `write_orderpro_files(session, today)` (WP15-B4) | The old layout: no heading, no quotes. The folder is the `orderpro_folder` setting |
| `pharmacy/services/accounts/transfer.py`, `pharmacy/reports/accounts.py` | `transfer_accounts(...)`, `last_transfer_date`, `transfer_table`, `write_transfer` (WP13-B1) | `LedgerEntry` rows move an amount from a debit code to a credit code. Codes are the `ledger_*` settings. Posted once, cancelled documents left out. Returns not posted yet. Daybook and transfer check read `LedgerEntry` |
| `pharmacy/reports/daybook.py`, `pharmacy/reports/accounts.py` | `daybook`, `daybook_table`, `transfer_check`, `transfer_check_table` (WP13-B2) | Day book for one day (opening is the `cash_opening_balance` setting plus earlier days) and the day-by-day check of bills against posted entries |
| `pharmacy/reports/viva.py` | `viva_lines`, `write_viva_file` (WP13-B5) | The daily Viva file for the company in `viva_company_id`, written to `viva_folder`; quantities come from the stock history |
| `pharmacy/reports/wise.py` | `billed_items`, `wise_lines`, `wise_bills` (WP11-B3) | The "More reports" and "Summary reports" pages and billed items: grouped sales with a total after each group. Each returns a `Table` |
| `pharmacy/reports/sales_returns.py` | `sales_returns`, `add_up_returns`, `notewise_table`, `register_table`, `ledger_table`, `net_sales` (WP11-B2) | Active returns by return date (customer, salesman, route and cash or credit are the bill's); cancelled ones are left out. `net_sales` gives the bills' net and the returns' net. Existing sales reports do not subtract returns. GST is in a return only for a whole-bill return, which the accountant has not confirmed (shop list question 27). |
| `pharmacy/services/billing/printing.py` | `bill_print_data`, `dummy_print_data` (WP07-B5) | Every printed bill, copy or preview reads from these. `amount_in_words` is `rupees_in_words` (WP16-B2) of the net amount; print it as it is. There is no bill format screen (D21): bills print on A4 from one fixed layout |
| `pharmacy/services/masters/suppliers.py`, `accounts.py`, `parties.py` | Supplier, bank and account, salesman and doctor masters (WP04-B2). Banks and accounts are one table, `Account` | Purchases use `Supplier`; receipts and supplier payments pick an `Account`. Do not make a second bank list |
| `pharmacy/common/dates.py` | `parse_expiry("01-30")` gives the last day of that month; `format_expiry(date)` gives `01-30` for printing | Use them wherever an expiry is typed or printed |
| `pharmacy/db/models/stock.py`, `pharmacy/services/stock/batches.py` | `Batch` (WP05-B1), `create_batch(...)`, `batches_for_product(...)` | Every purchase line makes its own batch; never merge batches. A batch starts with no stock. **Never change `batch.stock` or `product.stock` yourself**: only `post()` does |
| `pharmacy/services/stock/posting.py` | `post(session, movements, reason, reference, date)` with `Movement(batch, change)` and `Reason` (WP05-B3) | The only way to change stock. Call it inside the document's `unit_of_work`; it does not commit. To cancel, post the opposite movements. Never edit or delete a `StockMovement` row |
| `pharmacy/services/stock/batches.py` | `edit_batch`, `lock_batch`, `unlock_batch`, `split_batch` (WP05-B4) | Each one commits by itself: **never call them inside another `unit_of_work`**. A locked batch cannot be edited or split |
| `pharmacy/services/stock/verification.py` | `count_stock(session, user, [BatchCount(batch_id, shown, counted)], date)`, `check_stock(session)` (WP05-B4) | A count corrects stock with the reason "Stock verification". It does not make Shortage or Excess documents. Tests can use `check_stock(session) == []` after posting |
| `pharmacy/services/stock/transfer.py` | `transfer_product(...)`, `transfer_company_products(...)` (WP05-B4) | **The only way a product's code or company changes** |
| `pharmacy/services/billing/calculator.py` | `calculate_line(LineInput)`, `calculate_bill(lines, bill_discount)` (WP07-B1, BR-03, BR-04) | The only place bill and tax amounts are worked out. Do not repeat the sums elsewhere |
| `pharmacy/services/integrations/email.py` | `send_email(session, user, to, subject, body, attachments)`, `save_password(session, user, password)` (WP15-B2) | The only way to send email. Raises `SendFailed`. Call it outside any `unit_of_work`. Never store the password in the database or log it |
| `pharmacy/services/masters/taxes.py` | `tax_for_code(session, code)` returns `TaxRates(cgst, sgst, igst)` as `Decimal` percentages; also create, update, delete and search (WP03-B3) | Use it wherever a tax rate is needed (purchase, billing, returns). Save the rates on each line, so a later rate change never alters an old document |
| `pharmacy/services/masters/companies.py`, `categories.py`, `contents.py` | Create, update, delete (blocked if used) and search for each master | Copy this pattern for the WP4 masters. `_code_name.py` holds the shared rules for a master that is only a code and a name |
| `tests/core/conftest.py` | `user`, `company`, `details`, `product`, `logged` (reads the saved activity log), `product_stand_in` (a table that refers to the masters, for "cannot delete if used" tests) | Reuse them in every service test |
| `tests/golden/` | `read_golden("bills")` and the other CSV files (WP00-7). The columns are explained in `tests/golden/__init__.py` | Use them for golden tests. Do not edit the files by hand and never add real client data; `scripts/export_golden.py` makes them |
| `pharmacy/services/security/activity.py` | `log(session, user, screen, action, details)`: the activity log (FR-SEC-05). `list_activity(...)`: viewer with filters, administrators only | **Every service that saves or cancels a business document calls `log()` before it commits** (CLAUDE.md rule 10). Never log a password |
| `pharmacy/services/security/permissions.py` | `require_administrator(session, user)` | Use it in any service that only administrators may use |
| `pharmacy/common/logging_setup.py` | `configure_logging(data_folder)`: log file `logsilling.log` in the data folder, rotated at 1 MB, 5 old files kept | Called once at app start (see `docs/HANDOFF.md`) |
| `tests/core/security/conftest.py` | Lowers password hashing rounds so tests stay fast, plus an `admin` fixture | Reuse it; do not hash at full strength in tests |

**WP1 backend is complete** (WP01-B1 to WP01-B3). News and to-dos from Abhay are in `docs/HANDOFF.md`.

WP06-B1 purchase APIs: `pharmacy/services/purchase/entry.py` supplies `PurchaseItem`, `PurchaseRequest`, `preview_purchase`, `save_purchase`, `purchase_for_id`, `search_purchases` and `suggested_tax_mode`. `save_purchase` commits the purchase, separate batches, stock, latest prices and activity log together. Purchase arithmetic lives in `services/purchase/calculator.py` and follows HANDOFF B12; tax-exclusive rates and the Rs 1.00 adjustment limit remain provisional as recorded there. Aby selected the separate `CounterName.PURCHASE` series on 2026-12-13; it uses the entry date's financial year. Read historical prices and tax amounts from `PurchaseLine`, never recalculate them from the batch or tax master. Supplier payments remain a separate task.

WP06-B2 purchase changes: `request_for_purchase()` reconstructs edits from saved line snapshots. `edit_purchase()` and `cancel_purchase()` own their transaction and stock reversal; never change purchase stock directly. Edits retain the number and financial year; only same-year entry-date changes are allowed. Cancelled purchases remain stored; leave `Purchase.is_cancelled` rows out of purchase totals. Default `search_purchases()` excludes them; `include_cancelled=True` is for explicit lookup. Supplier invoice identity is supplier, normalized invoice number and calendar invoice year, excluding cancelled records. Free-only lines leave latest prices unchanged. Expired stock raises `ConfirmationNeeded`; retry with `confirmed=True` only after user confirmation.

WP06-B3 purchase-return APIs: `pharmacy/services/purchase/returns.py` supplies `ReturnItem`, `ReturnRequest`, `ReturnAmounts`, `preview_return`, `save_return`, `cancel_return`, `return_for_id` and `search_returns`. Every return links to an active purchase and its saved lines; preview and save refuse dates before the purchase's entry date or after today (optional keyword-only `today` for a fixed shop date) and quantities above the remaining paid/free quantities or current batch stock. `save_return` and `cancel_return` own their `unit_of_work`, stock posting and activity log; never change return stock directly. `CounterName.PURCHASE_RETURN` numbers by the return date's financial year, and cancelled numbers remain issued. Active returns block purchase edit/cancel. Default search excludes cancelled returns; historical batch, price and tax data comes from the saved return line. New return `net`/line `total` is the after-discount product value, with allocated GST stored separately for reference; accountant confirmation of that treatment remains pending in `docs/HANDOFF.md`.

WP08-B1 sales-return APIs. `pharmacy/services/returns/sales_returns.py` supplies `ReturnRequest`, `preview_return`, `save_return`, `cancel_return`, `return_for_id` and `search_returns`. Request items are `ReturnQuantity` records from `sales_calculator.py`. Preview and save accept an optional keyword-only `today` for a fixed shop date and default to the local system date. Both refuse dates before the original bill date or after today. Saving and cancellation own their unit of work, stock posting and activity log. `CounterName.RETURN` issues numbers by the return date's financial year, and cancelled numbers remain issued. Active returns block bill editing and cancellation. Historical batch, expiry, MRP and rate come from saved return lines. Default search excludes cancelled returns. Credit-note settlement is WP08-B3.

WP10-B2 company returns and damage: `pharmacy/services/claims/company_returns.py` (`ReturnItem`, `ReturnRequest`, `preview_return`, `save_return`, `cancel_return`, `return_for_id`, `search_returns`, `return_print_data`) and `damage.py` (`DamageItem`, `DamageRequest`, `preview_damage`, `save_damage`, `cancel_damage`, `damage_for_id`, `search_damage`, `damage_print_data`); reports in `pharmacy/reports/company_returns.py`. Both own their unit of work, stock posting (`Reason.COMPANY_RETURN`, `Reason.DAMAGE`) and activity log, take an optional keyword-only `today`, refuse dates before the batch's entry date or after today, and use `CounterName.COMPANY_RETURN` and `CounterName.DAMAGE`. A company return is value and stock only: no supplier dues, no debit note. An active return that uses a claim line blocks claim edit and cancel. To change one, cancel and enter it again. Rules are Abhay's B26 answers, marked `# ASSUMPTION B26`.

WP12-B1 stock reports: `pharmacy/reports/stock.py` supplies `register_table` (the WP15-B3 register for one company or all, with a total row), `closing_register(session, day)`, `stock_ledger(session, product_id, date_from, date_to)` (running balance), `stock_and_sales_status` (the monthly closing figures beside stock now) and `division_valuation`. Quantities for any past day come from the stock history; values use the product's latest purchase rate, as the old register did. Company returns show under "Other" in the register. Not yet compared with the old program's totals (HANDOFF B29).

WP12-B2 batch and expiry reports: `pharmacy/reports/batches.py` supplies `batch_details`, `productwise_batchwise`, `expiry_report(session, today)` (levels Expired, Urgent, Short from the `urgent_expiry_days` and `expiry_warning_days` settings, the same test as `allocate`), `expiry_level`, `non_moving` (no sale in the period; assumption, HANDOFF B30), `zero_stock` and `short_items` (below the reorder level). The zero-stock reset is not built (HANDOFF B30).

WP14-B4 to B7 backups: `pharmacy/services/backup/` supplies `local.create_local_backup` and `restore_local_backup`, `gdrive.connect_drive`, `drive_client`, `backup_to_drive`, `retry_drive_backup`, `delete_old_backups`, `list_drive_backups` and `restore_from_drive`, and `crypto.encrypt_backup`/`decrypt_backup`. Run Drive calls on a worker with its own session. After each successful `backup_to_drive`, call `delete_old_backups`: it removes only marked app-created files above the `drive_backup_retention` setting (12), and nothing before a first successful backup. The 90-day banner comes from `reminder.drive_reminder(session, today)`, which reads the last `succeeded` row of `backup_log`. `restore_from_drive(session, admin, file_id, password)` downloads, checks, decrypts and then calls the local restore, so the caller must close other screens first and restart afterwards. Tests use the fakes in `tests/backup/fakes.py`; never call Google.

WP14-B1 closing: `pharmacy/services/closing/daily.py` supplies `current_billing_date`, `change_billing_date_to_today`, `is_day_closed`, `require_open_day`, `close_sales_day` and `reopen_sales_day(session, administrator, day)`. A reopen is administrator only, removes that day's closure, takes no backup and writes the activity row "Reopen daily sales"; other closed days stay closed.

Screens (WP01-F1): to add a screen, write its widget under `pharmacy/ui/views/` and add a `Screen(code, title, group, factory)` to `SCREENS` in `pharmacy/ui/common/screens.py`; the menu and the user access check boxes then show it. The factory gets an `AppContext` (`session_factory`, `user`): open a session for each action and close it. Use `TableScreen` (`ui/common/table_screen.py`, table with buttons below), `FormDialog` (`ui/common/forms.py`) and `run_action`, `confirm` (`ui/common/messages.py`); never call `QMessageBox` in a screen, so tests can replace the messages. `services/database.py` `open_database` creates or upgrades the database at start, copying it first.

List screens and printed lists (WP03-F1): for a master list, subclass `MasterScreen` (`ui/common/master_screen.py`: search, Add, Edit, Delete, Print) and give `title`, `columns`, `load`, `dialog` and `remove`; `ui/views/masters/code_name.py` is the shortest example. Print any list with `list_html` and `preview` in `ui/common/printing.py` (A4, preview first, black text even in dark mode). To find a product on a screen use `ProductPicker`, and for a company drop-down `company_combo`, both in `ui/common/product_picker.py`. A screen holding unsaved details returns True from `unsaved()`, and the main window asks before leaving it.

## 5. How to add a table

1. Pull `develop` first, so your migration goes on top of the newest one.
2. Write the model in the right file of `pharmacy/db/models/` (see `FOLDER_STRUCTURE.md`). Add the module to `pharmacy/db/models/__init__.py`.
3. Money columns are `Numeric(12, 2)` in rupees, with plain names such as `mrp` or `purchase_rate` (never `_paise`). Date-times use `LocalDateTime`.
4. Generate the migration, with the file and revision named `wp<nn>_<name>`:
   ```
   alembic revision --autogenerate -m "settings and counters" --rev-id wp02_settings
   ```
5. Read the generated file and tidy it. Autogenerate **cannot** see expression indexes on SQLite (for example `lower(name)`): write those by hand, like `alembic/versions/wp01_users.py`.
6. **Adding a column to an existing table:** use `op.add_column(...)`, not `batch_alter_table`. A batch rebuild silently drops expression indexes such as `lower(username)` (this happened in WP01-B2 and a test caught it). Dropping a column needs a batch rebuild: drop such an index before it and create it again after, like `alembic/versions/wp01_user_lock.py`.
7. Run `pytest`. The guard tests check that there is one head and that migrations match the models.

## 6. Decisions already made (do not contradict them)

- **Numbering (D19, WP02-B2):** `next_number(session, CounterName.BILL, document_date)` in `pharmacy/services/numbering.py` is shared by cash and credit bills. Other document types use their own `CounterName`. Call inside the document's `unit_of_work`; it never commits or logs a document. Counters are keyed by financial-year start year (April-March) and series, start at 1, and never decrement. Cancelled committed numbers remain issued. Keep financial year in document uniqueness and references. A database write conflict requires retrying the entire document transaction after rollback, never only the numbering call. Client/accountant confirmation remains pending.

Full list in `docs/DECISIONS.md`. The ones that change how code is written:

- **No data migration (Q9).** The new software starts with an **empty database**, and the shop types everything in. Do not build the `.MDB` import (WP17). WP17 is dropped from the tracker (agreed 2026-12-12). You do not need the Access driver.
- **Money is stored in rupees, not paise (D15).** `Decimal` in Python, `Numeric(12, 2)` in the database: `125.50` means Rs 125.50. Never `float`. Round to 2 decimals through `money.py` before saving, because SQLite does not round or reject extra decimals. Add up and compare calculated totals in Python, not in SQL: SQLite does decimal sums as floats, so `0.10 + 0.20 = 0.30` is false there.
- **Several PCs later (D1, Q7).** One PC now, maybe two later. Keep code portable: SQLAlchemy only, no SQLite-only features in services, and document numbers issued inside a transaction.
- **Printing (D9):** an ordinary A4 printer. Everything prints on A4. No dot-matrix or thermal layouts.
- **Receipts pay the oldest bills first (Q15).** The due-bill check warns about bills due for payment (Q11).
- **Login lockout and passwords (D14):** 5 wrong passwords in a row lock the account until an administrator unlocks it. A correct login resets the count. The last active administrator is never locked. Passwords have at least 6 characters.
- **Duplicated legacy logic (Q18):** follow the newer copy.
- **Email (Q16):** the shop's own Gmail. Bills and invoices go out as PDF.

## 7. Do not build (dropped or deferred)

- WP17 data migration (Q9), and the `MEDICAL` form (Q12).
- E-return file `ESALES.XLS` (Q3): deferred. It becomes a change request only if the client asks.
- VAT and CST codes, and the VAT 5% and 14% report (D16): not needed, because the shop starts with an empty database.
- KFC cess (Q1): open. It is probably the Kerala Flood Cess, which ended in 2021. Do not build it until it is decided.
- Credit limit (Q5): open. "Warn only" is the default until decided. Do not build a block.

## 8. Handoffs and open points for Aby's tasks

Dated news and to-dos are in `docs/HANDOFF.md`. **Questions between the developers go in its "Questions and answers" section.** At the start of a session, show Aby every open question for Aby, and write each answer on its **Answer** line with the date, in the current branch. When you have a question for Abhay, add it there. Never guess an answer. When you finish something another developer must know about, add an entry under "For Abhay" there, in the same branch. The points below are the lasting ones.

- **Your Phase 0 tasks first:** WP00-2 (environment, plus an empty PySide6 window from `python -m pharmacy`) and WP00-4 (GitHub Actions CI: ruff check, ruff format --check, pytest on every PR to `develop`).
- **WP02-B1 (settings), D18:** `pharmacy/config.py` saves the chosen folder in `%LOCALAPPDATA%/Billing Software/config.json`, outside the database. Use `load_data_folder()` and `save_data_folder()` before opening the database. `suggest_data_folder()` honours the saved path; `BILLING_DATA_DIR` takes priority. Updating the path does not move an open database. `pharmacy/services/settings.py` supplies typed getters and `update_settings()`; its `data_folder` getter describes the open database and is read-only.
- **WP02-B3 (money):** this module is the only place rounding happens (half-up, BR-03, BR-04). Everyone else depends on it, so build it early.
- **WP01-T1:** starts after Abhay's WP01-B2 and WP01-B3 are merged. Build on the first-run helper from WP01-B2; do not rewrite it.
- **Document lines (WP06, WP08, WP10, and billing). These are MUST rules, because a batch can be edited and a product can be transferred later:**
  1. Every line table MUST have `batch_id` and `product_id` foreign keys wherever it is about a batch or a product.
  2. Every line MUST also save its own copy of `batch_no`, `expiry_date`, `mrp` and the rate used, when the document is saved.
  3. Showing, printing, editing or reporting an old document MUST read those four from the line, never from the batch.
  4. A line MUST NOT copy the product code or the company. Join through `product_id`, so that old documents follow a product transfer.
  5. Each of these needs a test: edit the batch after saving the document, and check that the document is unchanged.
- **The store master is yours, in WP03-B4** (agreed 2026-12-12). It is not part of WP03-B2.
- **Opening stock and opening balances:** needed because the shop starts empty (Q9). The tasks are not in the tracker yet. Wait until both developers agree.

## 9. When something is unclear

1. Look in `docs/SRS.md` (FR, BR and NFR IDs) and `docs/DECISIONS.md`.
2. A client question (SRS 11.2) still open: use the written default, and mark the code `# ASSUMPTION Q5: warn only; see SRS 11.2`.
3. An internal decision (SRS 11.1) still open: do not decide. Ask Aby.
4. The legacy behaviour and the SRS disagree: say so, and ask.
5. You cannot run the tests (for example, packages are not installed): say so. Never commit untested work.

## 10. Keeping this file current

When a rule, a shared helper, or a decision changes, update `AGENTS.md` and `CLAUDE.md` in the same commit, so both tools follow the same rules. News for the other developer goes in `docs/HANDOFF.md`.
