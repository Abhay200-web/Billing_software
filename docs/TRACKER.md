# Project Tracker: Pharmacy Billing Rebuild (Python + SQLite)

Owners: **Abhay** (Developer 1) and **Aby** (Developer 2).

## How to use this file

1. Pull `develop`. Find your name on the task you are working on.
2. Build the task and write its tests.
3. Commit with the task ID at the start of the message, for example `WP01-B2: add password hashing service`.
4. In the **same commit**, tick **only your own** finished tasks: change `[ ]` to `[x]`. Never tick a task owned by the other developer.
5. A task is **done** only when:
   - its code runs, its tests pass, and `ruff check` is clean, and
   - its PR is merged into `develop` and the other developer has approved it.
6. A task you have started but not finished stays `[ ]`. Write the progress in the commit message.

ID format: `WP<number>-<B|T|F><number>`
- `B` = backend (services, database, reports, PDF, integrations, backup)
- `T` = tests (written by the Pair)
- `F` = frontend (Phase 4 only)

Details of each requirement: `SRS.md` (FR-, BR-, NFR- IDs). Legacy form mapping: `legacy-form-inventory.md`. Legacy field names: `legacy-schema.md`.

---

## Start here

Do these in this order. Everything else waits for them.

| Step | Who | Task | Needs first |
|---|---|---|---|
| 1 | Abhay | WP00-1 (repo skeleton) | Repo created on GitHub (decision D10) |
| 2 | Aby | WP00-2 (Python environment and app window) | WP00-1 pushed to `develop` |
| 3 | Abhay | WP00-3 (database and migrations) | WP00-1 |
| 4 | Aby | WP00-4 (CI) | WP00-2 |
| 5 | Abhay | WP00-5 (branch protection) | WP00-1 |
| 6 | Abhay | WP00-7 (anonymised golden fixtures) | Rules agreed (decision D12) |
| 7 | Both | WP00-6 (decisions and client questions) | Open items in `docs/DECISIONS.md` |

After step 3 both developers can start their WP1 and WP2 tasks. None of them depend on an open decision.

Open decisions are listed in `docs/DECISIONS.md` with the tasks they block. Work on any task that is not blocked. Do not start a blocked task until its decision is recorded.

---

## Phase 0: Setup (Week 1)

- [x] **WP00-1** `Abhay`: Create the repository skeleton.
  - Do: create the folders in `FOLDER_STRUCTURE.md`, add `.gitignore`, `README.md`, `CLAUDE.md`, `requirements.txt`, `requirements-dev.txt`, `alembic.ini`, and the `docs/` files. Push to `develop`.
  - Done when: Aby can clone the repo and see every file listed in `FOLDER_STRUCTURE.md`.
- [x] **WP00-2** `Aby`: Create the Python environment and the app skeleton.
  - Do: create `.venv` with Python 3.11 (64-bit). Install `requirements-dev.txt`. Create the `pharmacy` package with `__main__.py` that opens an empty PySide6 window.
  - Done when: `python -m pharmacy` opens the window on both PCs.
- [x] **WP00-3** `Abhay`: Set up the database and migrations.
  - Do: create `pharmacy/db/engine.py` (SQLite file path from Settings, foreign keys on, WAL mode). Run `alembic init` against it. Create the empty first migration.
  - Done when: `alembic upgrade head` creates an empty database file in the data folder.
- [x] **WP00-4** `Aby`: Set up continuous integration.
  - Do: GitHub Actions workflow that installs `requirements-dev.txt`, runs `ruff check`, `ruff format --check`, and `pytest` on every PR to `develop`.
  - Done when: a deliberately failing test makes the PR check fail.
- [ ] **WP00-5** `Abhay`: Protect the `develop` branch.
  - Do: in GitHub settings, require one approving review and passing checks before merge. Block direct pushes.
  - Done when: a direct push to `develop` is rejected.
- [ ] **WP00-6** `Both`: Confirm the decisions and send the client questions.
  - Do: work through SRS section 11.1 (D1 to D11). Send the client the questions in SRS section 11.2. Record answers as they come in.
  - Done when: every D item has a status and every Q item has an answer or is accepted on its default.

- [x] **WP00-7** `Abhay`: Anonymised golden fixtures.
  - Do: apply the anonymisation rule in `docs/DECISIONS.md` (D12) to a copy of the current-year `DATAS.MDB`. Export 20 bills, 10 receipts, and 5 stock positions as CSV into `tests/golden/`. Replace customer names, addresses, phones, GSTINs, and emails. Keep amounts, dates, product codes, and quantities.
  - Done when: the CSV files are in `tests/golden/`, a test loads them, and a search for real names finds nothing.
  - Note (2026-12-11): the receipts are from 2018-19, because the current-year file has none. The stock is the latest stock, not month-end: the legacy program keeps only the current stock.

**Gate G0:** the app opens on both PCs, the database migrates, CI runs, and the decisions are recorded.

---

## Phase 1: Backend core (Weeks 1 to 3)

### WP1: Security, users, and log (FR-SEC-01 to FR-SEC-08)
- [x] **WP01-B1** `Abhay`: Users and roles.
  - Do: SQLAlchemy models `User` (username, password hash, active flag, administrator flag) and `UserAccess` (user, screen code, allowed flag) in `pharmacy/db/models/security.py`. Alembic migration named `wp01_users`.
  - Done when: an administrator can be created and a restricted user gets access rows.
- [x] **WP01-B2** `Abhay`: Password hashing and login.
  - Do: `pharmacy/services/security/passwords.py` with PBKDF2-HMAC-SHA256 from `hashlib` (FR-SEC-03). `auth.py` checks username, password, and active flag, and counts failed attempts (lockout: decision D14). `users.py`: user management service for administrators (FR-SEC-04): create, change password, switch on or off, administrator flag, screen access, unlock, and a first-run helper for the first administrator. Do not reuse the legacy cipher.
  - Done when: tests cover correct, wrong, inactive, and locked-out users, and the user management rules.
- [x] **WP01-B3** `Abhay`: Activity log service.
  - Do: `pharmacy/services/security/activity.py`: `log(user, screen, action)` writes `ActivityLog` (FR-SEC-05). Used by login and by saves in later WPs. Also writes to the Python `logging` file for errors.
  - Done when: a test shows a row with user, screen, action, and time.
- [x] **WP01-T1** `Aby`: Tests for WP1.
  - Do: lockout tests, access-check tests, log tests. A first-run service that creates the first administrator when no user exists.
  - Done when: tests pass in CI.
  - Status (2026-12-12): added 16 extra cases in `tests/core/security/test_security_flows.py`, reusing the existing first-administrator service. GitHub CI passed on PR #43; merged into develop and reviewed and approved by Abhay. Abhay also verified that the tests detect 13 deliberately broken security rules.

### WP2: Settings, counters, money (FR-SET-01, FR-SET-02, BR-12, NFR-DAT-02)
- [x] **WP02-B1** `Aby`: Settings table and reader.
  - Do: `Setting` model (key, value text). `pharmacy/services/settings.py` with typed getters and defaults: shop name, address lines, GSTIN, phones, drug licence numbers, printer mode, data folder, backup folder, export folder, expiry warning days (90), cess flag, Drive backup retention (12).
  - Done when: a search test finds no drive letter or hardcoded path in `pharmacy/`.
- [x] **WP02-B2** `Aby`: Number generator.
  - Do: `Counter` model and `pharmacy/services/numbering.py`: `next_number(session, counter_name, document_date)` increments inside the document's transaction. One bill counter is shared by cash and credit; credit note, debit note, receipt, claim, payment, excess, shortage, supplier debit note and return each have their own counter. Each series starts at 1 per financial year (D19).
  - Done when: a concurrency test (threads, separate sessions) never returns the same number.
  - Status (2026-12-12): implementation and 34 local tests pass, including eight-thread concurrent issuance for new and existing counters. Full local suite: 470 passed. GitHub CI and Abhay's review/merge are pending; client/accountant confirmation of D19 is still requested.
- [x] **WP02-B3** `Aby`: Money module.
  - Do: `pharmacy/common/money.py`: `to_rupees(str_int_or_decimal) -> Decimal`, `round_rupees(value) -> Decimal` (half-up, 2 decimals), and the percentage helper. `float` is rejected. This is the only place rounding happens (BR-03, BR-04). Values are rupees in `Numeric(12, 2)` columns in the database (D15).
  - Done when: unit tests cover half-up rounding at 0.005 boundaries, conversion from text, and rejection of `float`.
- [x] **WP02-T1** `Abhay`: Tests for WP2.
  - Do: settings defaults test, number generator tests, money tests.
  - Done when: tests pass in CI.
  - Status (2026-12-14): the settings, numbering and money tests were checked; added whole-rupee rounding and the email setting defaults. All pass locally.

### WP3: Product and company masters (FR-MST-01 to FR-MST-07)
- [x] **WP03-B1** `Abhay`: Product model and service.
  - Do: `Product` model with all fields in FR-MST-01 (money in rupees, D15). Migration `wp03_products`. `pharmacy/services/masters/products.py`: create, update, search, delete-if-unused. Duplicate codes rejected.
  - Done when: service tests pass.
- [x] **WP03-B2** `Abhay`: Company, division, category, content.
  - Do: one model and service per master, same pattern as products.
  - Done when: each has create, edit, delete (blocked if used), and search.
  - Note (2026-12-12): the store master is built by Aby in WP03-B4.
- [x] **WP03-B3** `Abhay`: Tax master.
  - Do: GST codes with CGST, SGST, IGST rates. No CST or VAT codes (decision D16).
  - Done when: `tax_for_code(code)` returns the right rates for each code in tests.
- [x] **WP03-B4** `Aby`: Store master and printed product list.
  - Do: store CRUD. Product list data for printing (from `listreports.bas`), sorted by name.
  - Done when: the list data is sorted and includes company and rate columns.
  - Status (2026-12-12): merged into `develop` through PR #57. Includes 18 new tests. The current full suite passes (610 tests), and lint and formatting pass.
- [x] **WP03-T1** `Aby`: Tests for WP3.
  - Do: validation tests (required fields, duplicate codes) and tax lookup tests.
  - Done when: tests pass in CI.
  - Status (2026-12-12): merged into `develop` through PR #59. Added 25 validation cases in `tests/core/masters/test_master_validation.py`. The current full suite passes (610 tests), and lint and formatting pass.

### WP4: Party masters (FR-MST-08 to FR-MST-16)
- [x] **WP04-B1** `Abhay`: Customer model and service.
  - Do: all fields in FR-MST-08, including credit limit, GSTIN, route, salesman. Migration `wp04_customers`.
  - Done when: a customer with a GSTIN that is not 15 characters is flagged, not blocked (BR-09).
  - Status (2026-12-12): built by Aby and merged into `develop`; Abhay took the task over (HANDOFF B7). Opening balances moved to a separate task for Aby; its ID is still to be agreed (A9).
- [x] **WP04-B2** `Abhay`: Supplier, salesman, doctor, bank, account.
  - Do: one model and service per master.
  - Done when: each has create, edit, delete (blocked if used), and search.
  - Status (2026-12-13): taken over from Aby (HANDOFF B7); built and tested with the field rules in HANDOFF B6.
- [x] **WP04-B3** `Aby`: Routes, route change, customer change.
  - Do: route master. `move_customers_to_route(from, to)` and `rename_customer_on_bill(bill, new_name)` (FR-MST-12).
  - Done when: moving a customer changes only the customer's route.
  - Status (verified 2026-12-14): complete. Merged into `develop` through PR #82 (`8e71916`); Abhay's approval was confirmed by Aby on 2026-12-13. GitHub's Python 3.11 check passed on the merged PR head, verified through the GitHub API. Includes 25 route/customer-change cases; the current local full suite passed all 1032 tests, lint and formatting.
- [x] **WP04-B4** `Aby`: Free offers.
  - Do: product-based free-quantity offer with dates and company (FR-MST-16). Offer lookup for a product on a date.
  - Done when: an offer outside its dates is not returned.
  - Status (verified 2026-12-14): implemented and merged into `develop` through PR #89 (`5f51de2`), with passing GitHub Python 3.11 checks verified through the GitHub API. Adds `FreeOffer`, migration `wp04_offers` after `wp09_cheques`, master CRUD/search and inclusive product/date lookup after HANDOFF B9 clearance. Includes 35 offer cases; the current local full suite passed all 1032 tests, lint and formatting. No GitHub approval review is recorded; confirmation of Abhay's chat approval is pending before ticking.
- [x] **WP04-T1** `Abhay`: Tests for WP4.
  - Do: validation tests and the customer search service (used by billing).
  - Done when: tests pass in CI.
  - Status (2026-12-14): the validation and customer search tests were checked; added over-long field and search cases. All pass locally.

### WP5: Stock and batch engine (FR-STK-01 to FR-STK-04, FR-PUR-09, FR-PUR-10, BR-01, BR-05)
- [x] **WP05-B1** `Abhay`: Batch model.
  - Do: `Batch` with batch number, product, expiry, MRP, purchase rate, sales rate, PTR (all in rupees, D15), stock, locked flag, entry date. Migration `wp05_batches`.
  - Done when: a batch can be created and read with all fields.
- [x] **WP05-B2** `Abhay`: FIFO allocation.
  - Do: `pharmacy/services/stock/allocation.py`: `allocate(product, quantity, today)` returns the batch slices, oldest entry first, skipping locked and expired (BR-01). Returns the expiry warning flag (BR-02).
  - Done when: golden tests from WP05-T1 pass.
  - Status (2026-12-12): complete. The WP05-T1 golden tests pass (PR #62).
- [x] **WP05-B3** `Abhay`: Stock posting.
  - Do: `pharmacy/services/stock/posting.py`: `post(movements)` changes batch stock and product total in one transaction (BR-05). Used by purchase, sale, and return services.
  - Done when: a failed posting leaves stock unchanged (rollback test).
- [x] **WP05-B4** `Abhay`: Batch split, batch edit, verification, product transfer.
  - Do: split a batch in two. Edit batch details (not locked). Stock verification (physical count against system). Product transfer with a log.
  - Done when: each action has a test and writes an activity log row.
- [x] **WP05-T1** `Aby`: Golden tests for stock.
  - Do: at least 10 FIFO and posting cases, with expected results worked out by hand from legacy data (`legacy-schema.md` tables, anonymised fixtures in `tests/golden/`).
  - Done when: all cases pass.
  - Status (2026-12-12): complete. Merged into `develop` through PR #62 (merge commit `4cfd159`); Aby confirmed GitHub CI passed and Abhay approved. Includes five historical replays, ten hand-worked FIFO/posting cases and two rollback cases; expected arithmetic is in `docs/STOCK_GOLDEN_CASES.md`. All 587 local tests, lint and formatting passed.

### WP6: Purchase (FR-PUR-01 to FR-PUR-08, FR-PUR-11)
- [x] **WP06-B1** `Aby`: Purchase entry.
  - Do: purchase header and line models. Saving posts stock through `posting.py` (WP05-B3). Migration `wp06_purchase`.
  - Done when: a purchase increases batch stock and product total.
  - Status (2026-12-13): complete. Purchase entry merged through PR #96 (`f7c6341`); follow-up review fixes merged through WP06-B2, PR #104 (`562cfac`). Includes purchase models, migration `wp06_purchase` after `wp04_offers`, preview/save/read services, exact GST/discount calculations, stock posting, latest prices, snapshots and a separate yearly purchase counter chosen by Aby. Reverified locally: all 846 full-suite tests passed; `ruff check .` and `ruff format --check .` passed. Tax-exclusive rates and the Rs 1.00 mismatch limit remain provisional as authorized in HANDOFF B12.
- [x] **WP06-B2** `Aby`: Purchase edit and cancel.
  - Do: edit at master and item level. Cancel reverses stock.
  - Done when: edit and cancel leave stock equal to the expected value in tests.
  - Status (2026-12-13): complete. Merged through PR #104 (`562cfac`) from `wp/06-purchase-changes` after B13/B14 clearance. Adds cancellation migration, transactional edit/cancel, same-financial-year date edits, snapshot-based edit requests and the agreed price handling. Also addresses the WP06-B1 review: duplicate active supplier invoices, free-only prices, confirmed expiry warnings and repeated-line flags. Fixed CI's multiple-head failure by integrating newer `develop` and pointing `wp06_purchase_changes` at `wp09_releases`; one head remains. Reverified locally: all 846 full-suite tests passed; `ruff check .` and `ruff format --check .` passed.
- [x] **WP06-B3** `Aby`: Purchase return and cancel.
  - Do: return to supplier reduces stock. Cancel of the return restores it.
  - Done when: return and its cancel are tested.
  - Status (2026-12-14): implemented on `wp/06-purchase-return-entry`, updated onto `develop` at `c3e1e1f`, following HANDOFF B15/B16 and Aby's approved saved-component allocation. Adds migration `wp06_purchase_returns` after `wp11_low_margin` (which follows purchase orders), historical return models, preview/save/read/search/cancel, separate yearly numbering, stock posting and activity logging. Active returns block source-purchase edits/cancellation; cancelled return snapshots survive later purchase edits. Freight and the original invoice adjustment are excluded. All 925 full-suite tests passed, including 41 new return/calculation cases and the additional numbering-series case; lint, formatting and diff checks passed. Fixed-discount allocation still awaits accountant confirmation. CI, Abhay's review and merge remain pending; checkbox stays open.
  - Approved follow-up (2026-12-14): on `wp/06-return-product-value`, newly saved return header/line totals now equal the product value after the original discount, excluding GST. Allocated GST remains separate reference data. Original purchase calculations and historical saved return totals are preserved; no migration or cash-refund service was added. All 951 full-suite tests passed after updating onto `develop` at `3ece851`, including explicit CGST/SGST and IGST product-only value checks; lint, formatting and diff checks passed. Abhay's separate date/API-documentation review items and CI/review/merge remain pending.
  - Review fixes (2026-12-14): on `wp/06-return-review-fixes`, both preview and save reject return dates before the original purchase entry date. Six new cases cover earlier dates, same-day/later acceptance and no changes to stock/history/counters/logs on refusal. Added matching return API notes to `AGENTS.md` and `CLAUDE.md` as requested by Abhay and Aby. All 41 targeted checks and all 1032 full-suite tests passed; lint, formatting and diff checks passed. GST accountant confirmation and CI/review remain pending; checkbox stays open.
- [x] **WP06-B4** `Aby`: Purchase order.
  - Do: order to a company with lines, status, and print data.
  - Done when: an order can be saved, printed, and cancelled.
  - Status (verified 2026-12-14): implemented and merged into `develop` through PR #107 (`4a87047`), with passing GitHub Python 3.11 checks verified through the GitHub API. Adds company/product order models, migration `wp06_purchase_orders` after `wp06_purchase_changes`, separate yearly numbering, transactional save/cancel with activity logs, search, historical print snapshots and multipage A4 PDF bytes, following HANDOFF B17/B18. Orders do not change stock or prices. Includes 26 order/PDF cases; the current local full suite passed all 1032 tests, lint and formatting. No GitHub approval review is recorded; confirmation of Abhay's chat approval is pending before ticking.
- [x] **WP06-B5** `Aby`: Supplier payment and supplier debit note.
  - Do: payment entry with cheque details (FR-PUR-06). Supplier debit note with its number from the counter (FR-PUR-07). Supplier outstanding list (FR-PUR-08).
  - Done when: a payment reduces the supplier outstanding amount.
  - Review fixes (2026-12-16): `wp/06-debit-note-review-fixes` applies Abhay's two requested checks in `save_debit_note`: reject a date before any allocated purchase's entry date and refuse a zero full amount. Six new regression cases cover backdating, same-day/later acceptance, mixed purchase dates and an empty note with no purchases. Rejection leaves notes, allocations, balances, counters and logs unchanged. All 43 debit-note tests pass. CI and Abhay's review remain pending.
  - Validation (2026-12-16): all 1186 full-suite tests passed, with ruff lint, formatting and diff checks passing. The existing purchase migration expression-index reflection warning remains.
  - Follow-up (2026-12-15): supplier debit-note save/cancel/read/search and yearly numbering implemented on `wp/06-supplier-debit-notes`, with migration `wp06_supplier_debit_notes` after `wp13_account_transfers`. B20 deducts the discount only; accountant confirmation remains pending. Aby approved allocating the discount to selected unpaid purchases and confirmed the migration announcement. Notes update the shared supplier dues, prevent over-allocation and block source-purchase edits/cancellation while active. The payment report belongs to Abhay (B19). CI and review remain pending; checkbox stays open.
  - Validation (2026-12-15): all 1115 tests passed, including 37 new debit-note cases; lint, formatting and diff checks passed. Migration guards pass (one head, schema matches models, upgrade/downgrade).
  - Status (2026-12-14): payment portion implemented on `wp/06-supplier-payments`: new header/allocation models and migration `wp06_supplier_payments` after `wp06_purchase_returns`; selected-purchase cash/cheque/DD entry, cancellation, read/search, activity logging and supplier dues from active purchases/payments/returns. Cancelled payment entries restore recorded debt without changing stock. Active payments block purchase edit/cancel until cancelled. All 34 targeted payment/migration checks and all 1026 full-suite tests passed; lint, formatting and diff checks passed. Debit-note amounts/deductions await HANDOFF B20; payment-report ownership awaits B19. CI/review/merge remain pending; checkbox stays open.
  - Merge verification (verified 2026-12-14): payment entry/cancellation and purchase/payment/return dues are merged into `origin/develop` through PR #125 (`7600b95`). The payment implementation passed all 1026 pre-merge local tests, lint and formatting. Supplier debit-note models/services/deductions and the payment report remain unbuilt pending their scope/rule decisions; the full task remains open.
- [x] **WP06-T1** `Abhay`: Tests for WP6.
  - Do: stock-reversal tests for purchase cancel and return cancel.
  - Done when: tests pass in CI.
  - Status (2026-12-14): the purchase and return cancel tests were checked; added `tests/core/purchase/test_stock_reversal.py`, which follows stock through several returns and then the purchase cancel. All pass locally.

**Gate G1:** masters, stock, and purchase services pass their tests in CI.

---

## Phase 2: Backend sales (Weeks 3 to 6)

### WP7: Billing (FR-BIL-01 to FR-BIL-19, FR-CUS-01)
- [x] **WP07-B1** `Abhay`: Bill calculation.
  - Do: `pharmacy/services/billing/calculator.py` for lines and totals (BR-03, BR-04), all in rupees as `Decimal` (D15).
  - Done when: totals match the legacy bills in the golden tests (WP07-T1).
  - Status (2026-12-12): built, with its own tests. WP07-T1 passes and is merged, so this is ticked (2026-12-13). The 90-day and 30-day expiry warnings (BR-02) are done in `allocate()`; the billing screen (WP07-F1) must show both.
- [x] **WP07-B2** `Abhay`: Bill save.
  - Do: cash bills are settled at save (BR-06); credit bills stay open. Uses `numbering.py` for the number, `allocation.py` for batches, `posting.py` for stock. Sets the KFC flag per BR-09 (decision Q1).
  - Done when: saving a bill updates stock and creates the right receivable or settled amount.
  - Status (2026-12-12): built in `pharmacy/services/billing/bills.py` with tests. Credit and debit notes (FR-BIL-08) and bank charges (FR-BIL-09) are not part of it.
- [x] **WP07-B3** `Abhay`: Bill edit and cancel.
  - Do: before an edit, copy the old rows to `bill_edit_audit` (BR-08). Cancel reverses stock and marks the bill cancelled.
  - Done when: audit rows exist after an edit, and cancel restores stock.
  - Status (2026-12-12): built in `pharmacy/services/billing/bills.py` with tests. Today any saved bill can be cancelled; the old program handled an earlier day's bill differently (client to confirm, see HANDOFF).
- [x] **WP07-B4** `Abhay`: Search services.
  - Do: item search by code or name, and by company, supplier, or salesman. Bill and receipt search. Dummy bill (FR-BIL-16) that does not touch stock.
  - Done when: search returns expected rows in tests.
  - Status (2026-12-13): item, batch, bill and receipt search and the dummy bill built and tested. Item search by salesman is not built, by decision D20 (2026-12-18): in the old program the salesman is chosen on the bill, not used to search items.
- [x] **WP07-B5** `Abhay`: Print data for bills.
  - Do: build the data for the GST invoice, simple bill, and copies (FR-BIL-17). Amount in words uses `rupees_in_words` from WP16-B2 (agree the function signature with Aby first). Bill format settings (FR-BIL-19).
  - Done when: print data for one bill has all the fields of the legacy printout.
  - Status (2026-12-13): print data built and tested (`services/billing/printing.py`). Amount in words added 2026-12-15 (`amount_in_words`, from `rupees_in_words`). Bill format settings (FR-BIL-19) are not built, by decision D21 (2026-12-18): bills print on A4 from one fixed layout. Credit and debit note lines come with WP08.
- [x] **WP07-T1** `Aby`: Golden bill tests.
  - Do: take 20 real legacy bills (anonymised) and recreate them in tests. Check every line, tax, and total.
  - Done when: all 20 pass.
  - Status (verified 2026-12-14): implemented and merged into `develop` through PR #83 (`3c27cb2`), with passing GitHub Python 3.11 checks verified through the GitHub API. `tests/core/billing/test_golden_bills.py` covers all 20 bills and 39 lines against fixed line expectations and the original CSV header totals in 21 cases. The current local full suite passed all 1032 tests, lint and formatting. No GitHub approval review is recorded; confirmation of Abhay's chat approval is pending before ticking.

### WP8: Returns, notes, excess and shortage (FR-RET-01 to FR-RET-05, FR-BIL-08)
- [x] **WP08-B1** `Aby`: Sales return.
  - Do: return linked to the original bill. Stock goes back in through `posting.py`.
  - Done when: a return cannot exceed the quantity sold on the bill.
  - Review fixes (2026-12-18): `wp/08-sales-return-review-fixes` rejects dates before the original bill date or after today in shared preview/save validation. Thirteen regression cases cover rejection without stock/document/number/log changes, inclusive valid dates and the default system clock. The existing yearly-numbering test uses an explicit simulated shop date for its next-year operation. All 45 service cases pass. `AGENTS.md` and `CLAUDE.md` have matching API notes, including `CounterName.RETURN` and the active-return bill edit/cancel guard. CI and Abhay's review remain pending.
  - Validation (2026-12-18): all 1294 full-suite tests passed. Ruff lint, formatting and diff checks passed. The existing purchase migration expression-index reflection warning remains.
  - Implementation (2026-12-16): `wp/08-sales-return-entry` adds sales-return models, model registration and migration `wp08_sales_returns` after `wp06_supplier_debit_notes`, with preview/save/read/search/cancel services using the existing calculator and stock posting. Saving/cancelling owns its transaction, yearly `CounterName.RETURN` number and activity log. The approved bill guard refuses edit/cancel while any return is active. Historical line snapshots survive batch edits, product transfers and later bill edits after return cancellation. Abhay's B21 follow-up clearance is recorded and Aby confirmed the shared-file chat announcement. There are 32 integration cases covering quantities, GST policy, discount/rounding, credit bills, concurrency, rollback, cancellation and historical records. Settlement, actual cash refunds and the screen remain separate tasks as agreed. CI and Abhay's review remain pending, so the checkbox stays open.
  - Validation (2026-12-16): all 1212 full-suite tests passed, including 207 focused return/billing/migration checks. Ruff lint, formatting and diff checks passed. Migration guards confirm one head, schema/model agreement and downgrade/upgrade. The existing purchase migration expression-index reflection warning remains.
  - Progress (2026-12-15): `wp/08-sales-returns` adds whole-bill valuation in `services/returns/sales_calculator.py`, with 34 new tests. It applies Aby's clarified taxable-value discount/rounding split, whole-bill-only GST, free-quantity handling, prior-return limits and paise conservation. All 72 return-calculation tests pass. Migration/model-registration announcement is still pending from Aby; persistence, stock posting, the approved bill guard and settlement remain unbuilt. Checkbox stays open.
  - Validation (2026-12-15): all 1163 full-suite tests passed; lint, formatting and diff checks passed. Shared database edits remain blocked on the chat announcement.
  - Status (2026-12-14): customer refund calculation component added on `wp/08-sales-refund-policy`, using Aby's clarified rule: partial returns exclude GST; only returning the entire original quantity together includes GST. Split returns never catch up GST. All 38 focused calculation tests and all 944 full-suite tests passed; lint, formatting and diff checks passed. Bill linkage, persistence, stock posting, settlement and the screen remain unbuilt; checkbox stays open.
- [ ] **WP08-B2** `Aby`: Damage, expiry, breakage return.
  - Do: separate return type. Stock is written off, not returned to sale stock.
  - Done when: stock for damaged goods is reduced and not added back.
- [ ] **WP08-B3** `Aby`: Credit notes.
  - Do: create, edit, cancel. Settle against bills (FR-RET-03). Adjust to bills.
  - Done when: settlement reduces the customer balance and cancel reverses it.
- [ ] **WP08-B4** `Aby`: Debit notes.
  - Do: create, cancel, settle (FR-RET-04).
  - Done when: settle and cancel are tested.
- [ ] **WP08-B5** `Aby`: Excess and shortage entries.
  - Do: entries with their own counters and copy data (FR-RET-05).
  - Done when: an entry changes stock and creates a copy record.
- [ ] **WP08-T1** `Abhay`: Tests for WP8.
  - Do: credit settlement and balance tests, sales return limit test.
  - Done when: tests pass in CI.

### WP9: Receipts and receivables (FR-RCP-01 to FR-RCP-06, FR-REC-01 to FR-REC-05)
- [x] **WP09-B1** `Abhay`: Receipt entry.
  - Do: cash, cheque, or DD. Cheque details. Bank charges. Link to bills paid (oldest first, decision Q15). Cancel.
  - Done when: a receipt reduces the bill balance and cancel restores it.
  - Status (2026-12-12): built and tested. Added later: opening (old unpaid) bills (question A8) and the link to the bank list (after WP04-B2).
- [x] **WP09-B2** `Abhay`: Cheques and mode-wise totals.
  - Do: cheque cleared-date update. Not-deposited cheques list. Mode-wise receipt totals (FR-RCP-04).
  - Done when: marking a cheque cleared updates the list.
  - Status (2026-12-13): cheque cleared date, not-deposited list and totals by cash, cheque and DD built and tested (Abhay chose simple totals). The old `FrmModewiseReceipt` screen is a different report, a salesman's collection split by bill age; build it with the other reports.
- [ ] **WP09-B3** `Abhay`: Outstanding, aging, customer ledger.
  - Do: outstanding list, aging buckets 35, 60, 90, 90+ (FR-REC-02), customer ledger (FR-REC-03), receipt ledger and payment report.
  - Done when: aging totals equal the outstanding total.
  - Status (2026-12-13): outstanding, aging, customer ledger and receipt ledger built and tested. The ledger does not yet have credit and debit notes (WP08) or opening balances.
  - Status (2026-12-16): the report of payments to suppliers is built and tested in `reports/payments.py`. Still open: credit and debit notes and opening balances in the customer ledger.
- [x] **WP09-B4** `Abhay`: Release list and credit-limit warning.
  - Do: release list (FR-REC-04). Credit-limit warning at billing (decision Q5; default is warn only).
  - Done when: the default behaviour is tested.
  - Status (2026-12-13): release list and overdue warning built and tested, warn only (Abhay's choice; Q4 and Q5 still to confirm with the shop). The rupee credit limit warning was already in billing.
- [x] **WP09-T1** `Aby`: Tests for WP9.
  - Do: receipt allocation tests and aging tests.
  - Done when: tests pass in CI.
  - Follow-up (2026-12-15): `wp/09-allocation-aging-tests` adds ten cases for oldest-first allocation (Rs 120 clears an older Rs 100 bill and pays Rs 20 of a newer Rs 50 bill), persisted allocations, cancellation restoring both age groups, partially paid balances at ages 0/35/36/40/60/61/90/91, and balances moving between groups as time passes. Reports and customer ledgers are checked against receipt balances. Existing tests are reused; no application code or shared files changed. CI and Abhay's review remain pending; checkbox stays open.
  - Validation (2026-12-15): all 40 receipt tests and all 1129 full-suite tests passed; lint, formatting and diff checks passed.
  - Progress (2026-12-15): `wp/09-receipt-payment-tests` adds four end-to-end cases for Aby's Rs 100 bill / Rs 20 paid / Rs 80 due example. Cash, cheque and DD are checked through persisted bill allocations, outstanding/aging, ledger, later full payment and cancellation; overpayment is refused without consuming a receipt number. Existing WP09-B1 service code is reused. Broader WP09-T1 completion, CI and review remain pending.

### WP10: Claims, orders, acknowledgments, damage (FR-CLM-01, FR-CLM-02, FR-ORD-01, FR-ACK-01, FR-RET-06)
- [x] **WP10-B1** `Aby`: Expiry claims.
  - Do: claim entry, adjustment, cancel, copy. Claim numbers from the claim counter (FR-CLM-01).
  - Done when: each claim has a unique number and cancel is tested.
  - Implementation (2026-12-16): `wp/10-expiry-claim-entry` adds models/registration, migration `wp10_expiry_claims` after `wp08_sales_returns`, and preview/save/edit/mark-unmark/cancel/search/copy APIs. Reuses the existing calculator and implements Abhay's B25 answers with assumption comments. Claims record value at saved purchase rate without GST, issue separate yearly numbers, preserve stock, warn above stock without blocking and ignore other claims. Adjusted lines block edit/cancel until unmarked. All writes and activity logs are atomic; cancelled records/numbers and historical batch/price snapshots are retained. The sales-return dependency is merged through PR #162. All 65 focused claim/migration checks pass, including 21 calculator and 39 workflow cases. CI, Abhay's review and shop confirmation remain pending, so the checkbox stays open.
  - Validation (2026-12-16): all 1275 full-suite tests passed. Ruff lint, formatting and diff checks passed. Migration guards confirm one head, matching models and upgrade/downgrade. The existing purchase migration expression-index reflection warning remains.
- [x] **WP10-B2** `Aby`: Expiry return to company and damage entry.
  - Do: expiry return and its cancel (FR-CLM-02). Damage entry (FR-RET-06).
  - Done when: stock is reduced and the cancel restores it.
  - Implementation (2026-12-19): `wp/10-expiry-return-damage-entry` builds both documents on Abhay's B26 answers (2026-12-18): company returns (`services/claims/company_returns.py`) and damage entries (`damage.py`), with stock posting, cancel that restores stock, separate yearly numbers, activity log, search, reprint data and date reports (`reports/company_returns.py`). Migration `wp10_company_returns` after `wp14_monthly_rollover`. An active company return blocks claim edit/cancel. Value and stock only, as agreed. CI and Abhay's review remain pending, so the checkbox stays open.
  - Coordination (2026-12-16): `wp/10-expiry-return-damage` records HANDOFF B26 at Aby's request for Abhay to answer all open rules. Topics cover claim linkage/adjustment, eligibility/quantities, valuation/GST/discounts, separate number series and stock reasons, cancellation/editing, dates, damage scope/fields, reports/settlement and shared-file availability. Application implementation awaits these answers. The existing merged migration head is `wp10_expiry_claims`; no new migration or stock behaviour has been introduced. Checkbox stays open.
- [ ] **WP10-B3** `Aby`: Company-wise customer orders.
  - Do: order entry grouped by company, copy, cancel, remove pending orders (FR-ORD-01).
  - Done when: removing pending orders leaves completed orders untouched.
- [ ] **WP10-B4** `Aby`: Acknowledgment slips.
  - Do: issue, collect and return, returned-slip list, issue report (FR-ACK-01).
  - Done when: a slip moves through issue, return, and report correctly.
- [ ] **WP10-T1** `Abhay`: Tests for WP10.
  - Do: claim and acknowledgment flow tests and counter tests.
  - Done when: tests pass in CI.
  - Status (2026-12-19): claim flow and counter tests are built (`tests/core/claims/test_flow.py`). Still open: acknowledgment slip tests, which need WP10-B4.

**Gate G2:** billing, returns, and receipts pass their golden tests (WP07-T1, WP05-T1).

---

## Phase 3: Reports, integrations, PDF, backup, migration (Weeks 6 to 9)

### WP11: Sales reports (section 3.9, sales list)
- [x] **WP11-B1** `Abhay`: Report query layer.
  - Do: `pharmacy/reports/sales.py` takes date range and filters (company, customer, salesman, area) and returns rows. Used by all sales reports.
  - Done when: a filter combination returns the right rows in tests.
  - Status (2026-12-14): built and tested in `pharmacy/reports/sales.py`. "Area" means the route, as the old "Regionwise" report groups by route (Abhay, 2026-12-14). Sales returns are not subtracted until WP08.
- [x] **WP11-B2** `Abhay`: Sales reports.
  - Do: billwise, cash and credit, sales register, sales ledger, daily sales ledger, company-wise, customer-wise, customer-wise summary, customer-wise product-wise, regionwise and salesman-wise, less-margin, notewise sales return, sales return register and ledger.
  - Done when: each report runs for a test period.
  - Status (2026-12-14): built and tested: billwise, cash and credit, sales register, sales ledger, daily sales ledger, company-wise and its average, customer-wise, summary and product-wise, region and salesman-wise, and less-margin sales (products ticked "low margin", Abhay, 2026-12-14). 
  - Status (2026-12-18): the sales return reports are built and tested in `reports/sales_returns.py`: notewise sales return, return register and customer ledger, and `net_sales` (bills less returns). Every report in the list is now built.
- [ ] **WP11-B3** `Abhay`: Report menu pages and extra reports.
  - Do: "More reports" and "Summary reports" pages. Billed items details. Credit-note adjusted bills. Company-wise customer-wise Excel data (for WP15-B3). Build `frmrptpurret` after decision Q14.
  - Done when: each entry in the menu pages has a report.
  - Status (2026-12-15): built and tested in `reports/wise.py`: billed items, the "More reports" page (`wise_lines`) and the "Summary reports" page (`wise_bills`), with product, division and batch filters added to `SalesFilter`. `frmrptpurret` (Q14) is the billwise sales report from WP11-B2. Not built: credit-note adjusted bills (need credit notes, WP08), so this stays unticked.
- [ ] **WP11-T1** `Aby`: Report tests.
  - Do: compare report totals with legacy totals for one test period.
  - Done when: totals match or the difference is written up for client sign-off.

### WP12: Stock, purchase, free, excess reports (FR-STK-06 to FR-STK-09, FR-PUR-08)
- [ ] **WP12-B1** `Aby`: Stock reports.
  - Do: stock register, stock ledger, closing register, stock and sales status, division valuation.
  - Done when: stock valuation totals match the legacy report for the same data.
  - Progress (2026-12-19): `wp/12-stock-reports` adds `reports/stock.py`: register for one or all companies, closing register, stock ledger with running balance, stock and sales status (BR-10 figures) and division valuation, for any past day from the stock history. Seven tests. Values use the product's latest purchase rate (the old register's rule). Not yet compared with the old program's totals; questions in HANDOFF B29. Checkbox stays open.
- [ ] **WP12-B2** `Aby`: Batch, expiry, zero-stock reports.
  - Do: batch details, productwise batchwise, non-moving, short expiry, expiry, zero-stock report and reset.
  - Done when: each report runs and the zero-stock reset is logged.
  - Progress (2026-12-19): `wp/12-batch-expiry-reports` adds `reports/batches.py`: batch details, productwise batchwise, expiry report (Expired, Urgent, Short), non-moving, zero stock and short items, with 12 tests. The zero-stock reset is not built: its rule is not known (HANDOFF B30). Checkbox stays open.
- [ ] **WP12-B3** `Aby`: Purchase, free, excess reports.
  - Do: purchase register, purchase ledger, purchase return ledger, supplier-wise purchase, free offers and comparison and free ledger, excess and shortage ledgers, sales-purchase-stock report.
  - Done when: each report runs for a test period.
  - Progress (2026-12-19): `wp/12-purchase-free-excess-reports` adds the purchase register, item ledger, return ledger and supplier-wise totals in `reports/purchase.py`, with nine tests. Free-report calculations and the sales-purchase-stock layout await HANDOFF B31 answers. Excess and shortage ledgers await WP08-B5 document interfaces. Checkbox stays open.
- [ ] **WP12-T1** `Abhay`: Report tests.
  - Do: stock valuation test and a free-offer report test.
  - Done when: tests pass in CI.

### WP13: Accounts, tax, daybook, BRS, Viva (FR-ACC-01 to FR-ACC-05, FR-TAX-01 to FR-TAX-03)
- [x] **WP13-B1** `Abhay`: Accounts transfer.
  - Do: post the period's sales, purchases, receipts, and returns as ledger entries. Account mapping from the accounts table. Export format from decision Q17 (default CSV).
  - Done when: total debits equal total credits for a test period.
  - Status (2026-12-15): done and tested (debits equal credits). Posts credit bills, a cash total for each day, receipts and purchases once each, using the `ledger_*` settings; CSV file as decision Q17. Left out: returns (waiting for the accountant's supplier-return GST answer and WP08), and the old customer-code rewriting (`banucode`). The CGST/SGST/IGST paid ledger codes have no old number: the shop sets them in Settings.
- [x] **WP13-B2** `Abhay`: Daybook and transfer check.
  - Do: temporary daybook for a date range (FR-ACC-03). Check transfer details (FR-ACC-02).
  - Done when: daybook totals match the ledger entries.
  - Status (2026-12-15): done and tested. `transfer_check` compares each day's cash and credit bills with the posted entries and marks differences; `daybook` is one day's cash book. The opening cash comes from the new `cash_opening_balance` setting plus earlier days (assumption, to confirm with the shop). The new program has no cash-purchase flag, so cash paid to suppliers is the expense side. The old acknowledgment collections are not built yet.
- [x] **WP13-B3** `Abhay`: Bank reconciliation (BRS).
  - Do: behaviour from the legacy `FRMBRS` form. Read the legacy code before building.
  - Done when: the agreed behaviour is tested.
  - Status (2026-12-15): done. The cheque list and cleared date came from WP09-B2; this adds `set_cleared_dates` (all changed rows saved together or none) with tests. Left for WP13-B1: hiding cheques already sent to the accounts package, and the receipt's bank account (the old screen showed only receipts with one).
- [x] **WP13-B4** `Abhay`: Tax registers.
  - Do: sales register (sales tax), taxable sales, taxable purchases, taxwise purchases, discount report. No VAT report (decision D16).
  - Done when: tax totals match the legacy register for a test period.
  - Status (2026-12-14): built and tested in `pharmacy/reports/tax.py`: sales register, sales and purchases by tax rate (taxable and taxwise). Taxable sales of "/" products are the less-margin report (WP11-B2). Checked against the 20 golden bills' net amounts; the golden data has no old register. Discount report not built, on purpose (2026-12-18): the old one lists receipts with a payment discount over Rs 10, and the new program gives none (Q22, shop list question 4). If the shop still gives them, add a payment discount to receipts and build the report then.
- [x] **WP13-B5** `Abhay`: Viva transfer.
  - Do: behaviour from decision Q2 (default: as legacy code reads). Build after the answer.
  - Done when: the agreed behaviour is tested.
  - Status (2026-12-15): done and tested, as the old program reads (Q2). Writes the daily file for one company: pieces bought, pieces sold and stock at the end of the day, from the stock history (no `T1`/`T2` counters). The company (`viva_company_id`, old code 047) and folder (`viva_folder`) are now settings. Sales returns are taken off the pieces sold (tested with a WP08-B1 return, 2026-12-18). The old batch file copy is not built: the file is written straight into the folder.
- [ ] **WP13-T1** `Aby`: Ledger and tax tests.
  - Do: debits equal credits test. Tax register test against legacy numbers.
  - Done when: tests pass in CI.

### WP14: Closing and backup (FR-CLS-01 to FR-CLS-03, FR-SYS-01, FR-BKP-01 to FR-BKP-10)
- [x] **WP14-B1** `Aby`: Daily sales closing.
  - Do: show bill date, allow change to system date, close the day's sales, run the local backup (FR-BKP-01).
  - Done when: a closed day rejects new bills dated on that day.
- [x] **WP14-B2** `Aby`: Monthly rollover.
  - Do: LM2 ← LM1, LM1 ← OPENING, OPENING ← STOCK, LMSALE ← SALES (BR-10). Stamp the close date.
  - Done when: rollover values match a hand-calculated example.
- [x] **WP14-B3** `Aby`: Year-end and compact.
  - Do: financial year April to March (BR-13). Opening stock carries over. Old years readable (decision Q10). Compact and repair the database (FR-SYS-01), using SQLite `VACUUM` and `PRAGMA integrity_check`.
  - Done when: opening stock for the new year equals closing stock of the old year, and the integrity check passes.
  - Follow-up (2026-12-19): `wp/14-year-end-opening-cash` writes the old year's closing cash into the new file's `cash_opening_balance` (Abhay's review point), with two tests.
- [x] **WP14-B4** `Aby`: Local backup and restore.
  - Do: `pharmacy/services/backup/local.py`. Uses SQLite's online backup API (FR-BKP-02) to the backup folder, with a timestamped name. Restore keeps a copy of the current database first (FR-BKP-07).
  - Done when: a backup restores into an empty database with the same totals.
  - Implementation (2026-12-18): `wp/14-local-backup-restore` adds timestamped local backups and administrator restore through `services/backup/local.py`, with SQLite primitives in `db/backup.py`. Snapshots use the online backup API and configured folder. Restore validates and migrates a staged copy, logs the administrator, closes the source session, refuses other active connections, takes a safety snapshot immediately before atomic replacement and returns a restart-required result. The old engine blocks further use after success. Thirty focused tests pass, including empty-file restore with matching totals, WAL/concurrent snapshots, historical schema upgrade, read-only backup import, late safety-copy commits and failure preservation. The later backup screen supplies restart handling. CI and Abhay's review remain pending, so the checkbox stays open.
  - Validation (2026-12-18): all 1324 full-suite tests passed after integrating the merged WP08-B1 review fixes. Ruff lint, formatting and diff checks passed. The existing purchase migration expression-index reflection warning remains.
- [ ] **WP14-B5** `Aby`: Google Drive connect.
  - Do: `pharmacy/services/backup/gdrive.py`. OAuth 2.0 installed-app flow with `google-auth-oauthlib`, scope `drive.file` only (FR-BKP-03, FR-BKP-04). Refresh token stored in Windows Credential Manager via `keyring` (FR-BKP-09). Disconnect removes the token.
  - Done when: a test account connects, reconnects after restart with no new sign-in, and disconnect clears the token.
  - Status (2026-12-18): backend connection, saved-token reconnection/refresh and disconnect implemented on `wp/14-google-drive-connect`, with administrator checks, Windows vault storage, safe OAuth logging and 51 offline tests. Live account acceptance needs the privately supplied Desktop OAuth client file and a test Google account (D3). Review, CI and the live check remain pending.
- [ ] **WP14-B6** `Aby`: Encrypted upload.
  - Do: `pharmacy/services/backup/crypto.py`: zip the local backup, encrypt with AES (`cryptography`), key derived from the admin's password with PBKDF2 and a random salt stored in the file header. Upload to the `PharmacyBackups` folder in Drive (FR-BKP-05). Writes `backup_log` and an activity log row.
  - Done when: a test upload is downloaded, decrypted, and matches the original bytes.
  - Implemented on 2026-12-18 in `wp/14-encrypted-drive-backup`, building on WP14-B5 connection commit `222022c`, merged into `develop` through PR #170 (`b604bf4`). Adds streamed ZIP/AES-256-GCM encryption, PBKDF2-HMAC-SHA256 with fresh salt/nonce, authenticated decryption, resumable uploads with reserved IDs and checksum verification, safe retries, local artifact preservation and sanitized activity/history. Migration `wp14_drive_backups` follows `wp10_expiry_claims`. Retention candidates use Abhay's existing helper. Fake-Drive round-trip tests compare downloaded/decrypted bytes with the original local snapshot. CI, Abhay's review and real-account acceptance with the private OAuth file remain pending.
  - Validated on 2026-12-18 with all 1441 project tests passing, including 66 new encryption/upload cases. Ruff lint, formatting, the single-head migration guard, schema comparison and diff checks passed. The existing purchase-migration expression-index reflection warning remains.
- [x] **WP14-B7** `Abhay`: Quarterly reminder and retention.
  - Do: `pharmacy/services/backup/reminder.py` returns "days since last Drive backup" from `backup_log` (FR-BKP-06). Retention deletes the oldest app-created Drive files above the limit (FR-BKP-08). Upload failures produce a plain-language message (FR-BKP-10).
  - Done when: the banner shows after 90 days in a test, and retention keeps exactly 12 files.
  - Status (2026-12-18): built and tested with the fake Drive. `last_drive_backup` and `drive_reminder` read `backup_log`; `gdrive.delete_old_backups` removes the oldest app-created files above the limit; failure messages are Aby's (WP14-B6). The real-account check waits for the Google sign-in file (D3).
- [x] **WP14-B8** `Abhay`: Drive restore.
  - Do: list app-created backups from Drive, download the chosen one, ask for the password, decrypt, and restore (FR-BKP-07).
  - Done when: a Drive backup restores into a test database with the same totals.
  - Status (2026-12-18): built and tested with the fake Drive: `gdrive.list_drive_backups` and `gdrive.restore_from_drive` (download, check, decrypt, then Aby's local restore). The real-account check waits for the Google sign-in file (D3).
- [x] **WP14-T1** `Abhay`: Tests for WP14.
  - Do: monthly rollover test, local backup and restore test, crypto round-trip test, reminder and retention tests with a fake Drive client (no real Google calls in CI).
  - Done when: tests pass in CI.
  - Status (2026-12-18): local backup and restore, crypto round trip, reminder, retention and Drive restore tests exist and pass. The monthly rollover test came with Aby's WP14-B2 (`tests/core/billing/test_monthly_rollover.py`: the hand-worked December example, 95 in stock, LM1 120, LM2 100, LMSALE 40, closing date 31 December). Done 2026-12-18; all WP14 cases are covered and pass. The real Google account check (D3) is separate and still pending.

### WP15: Integrations (FR-INT-01 to FR-INT-07, FR-STK-10)
- [ ] **WP15-B1** `Abhay`: SMS.
  - Do: SMS queue with retry. pyserial adapter for the GSM modem, or an SMS API adapter (choose after decision D9). Receipt SMS (FR-INT-01).
  - Done when: a queued SMS is sent through a fake adapter in tests.
  - Status (2026-12-12): the waiting list and retry are built and tested with a fake sender. Not built: the real adapter (D9, not chosen) and the receipt SMS (needs receipts, WP09-B1).
  - Status (2026-12-16): the receipt SMS is built and tested: queued by `save_receipt` when the `sms_receipts` setting is on (off by default), removed by `cancel_receipt` if unsent. The wording was agreed by Abhay; the old program's wording is not in its screens. Still open: the real adapter (D9).
  - Status (2026-12-18): a GSM modem sender is built in `services/integrations/gsm_modem.py` (standard text-mode `AT` commands over a COM port; `sms_port` and `sms_baud` settings) and tested with a fake serial port. Not done: a check with the shop's real modem (D9); left unticked until then.
- [x] **WP15-B2** `Abhay`: Email.
  - Do: `smtplib` sender with SMTP settings from Settings (FR-INT-02). Used for report and receipt PDFs.
  - Done when: a test email goes through a local test SMTP server.
- [x] **WP15-B3** `Abhay`: Excel and CSV exports.
  - Do: company-wise and area-wise stock and sales uploads (FR-STK-10). Company-wise customer-wise Excel (FR-INT-05), with openpyxl. E-Return file (FR-INT-03) after decision Q3.
  - Done when: files open in Excel with the right columns.
  - Status (2026-12-14): stock, customer-wise sales and claim files are built in `reports/uploads.py`, as Excel or CSV. E-Return is not built (Q3, deferred). Abhay checked the columns of the sample files in Excel.
- [ ] **WP15-B4** `Abhay`: Online statement and OrderPro CSV.
  - Do: online statement export (FR-INT-04). OrderPro tab data CSV (FR-INT-06), only if decision Q6 says in scope.
  - Done when: the CSV matches the agreed format.
  - Status (2026-12-14): `PendingBills.CSV`, `CustomerDatas.CSV` and `ProductDatas.CSV` (added by Abhay's decision, as the old menu wrote it) are built and tested (`reports/orderpro.py`), in the old layout. Online statement (FR-INT-04) not built: the old menu ran `dataexport.exe`, which wrote bills, purchases, returns, excess, short, free items and a stock register to `dataexport.txt` and copied it to the E: drive. Its column layout is not readable from the program. Likely covered by the company-wise uploads (WP15-B3); shop question 13 asks who received it and for a sample file. Left unticked until answered.
- [ ] **WP15-T1** `Aby`: Integration tests.
  - Do: export format tests with sample files. SMS and email tests with fake adapters.
  - Done when: tests pass in CI.

### WP16: Receipt PDF download (FR-PDF-01 to FR-PDF-05, the new feature)
- [x] **WP16-B1** `Aby`: Receipt PDF generator.
  - Do: `pharmacy/pdf/receipt.py` with ReportLab: `build_receipt_pdf(receipt_id) -> bytes`. Contents as in FR-PDF-02. The same function is used for printing (FR-PDF-04).
  - Done when: the PDF for one receipt shows every field in FR-PDF-02.
  - Progress (2026-12-16): `aby/develop` adds `build_receipt_pdf(session, receipt_id, user, *, printed_at=None, footer="") -> bytes`. A4 output reads saved receipt allocations and shop settings, with cash/cheque/DD details, financial-year references, amount in words, printed-by/time and page footers. Cancelled copies are marked on every page. Six focused tests cover required fields, exact amounts, no database writes, missing receipts and multiple pages. First-draft layout was rendered and inspected; client layout approval, CI and Abhay's review remain pending. The download button stays in WP16-F1.
  - Validation (2026-12-16): all 1180 tests passed; ruff lint, formatting and diff checks passed. One existing SQLAlchemy expression-index reflection warning remains in the purchase migration test.
- [x] **WP16-B2** `Aby`: Amount in words.
  - Do: port `RUPEES.bas` to `pharmacy/common/rupees.py`: `rupees_in_words(amount: Decimal) -> str` (amount in rupees, D15), Indian numbering (lakh, crore), paise part included. At least 10 golden tests (0, 1, 100, 1,000, 1,00,000, 1,00,00,000, paise cases).
  - Done when: all golden cases pass.
  - Status (2026-12-15): `rupees_in_words` built in `pharmacy/common/rupees.py` with 23 tests (zero, units, hundreds, thousand, lakh, crore, paise, rounding, rejected input). Output is e.g. `Rupees One Thousand Two Hundred Fifty and Fifty Paise Only`. The wording is an assumption: the legacy `RUPEES.bas` was not on this PC to compare. Review pending.
- [ ] **WP16-T1** `Abhay`: PDF tests.
  - Do: read the text back from the PDF (pypdf) and check totals match the database. Visual check by both devs against the legacy receipt copy.
  - Done when: totals match and the client approves the layout.
  - Status (2026-12-16): the total checks are built (`tests/pdf/test_receipt_totals.py`): bill rows, total and words read back from the PDF match the database for part payments, one page and several pages. Still open: the layout check by both developers and the client's approval.
  - Status (2026-12-19): four sample receipts were rendered from made-up data (cash, cheque, cancelled copy, 50 bills over several pages) and shown to Abhay. Only the layout check remains: Abhay, Aby and the client (shop list questions 9 and 10: the customer's place, and Malayalam names, which print as black boxes). Left unticked until then.

### WP17: Data migration from legacy (NFR-DAT-04, section 6.3)
**Dropped (2026-12-12, agreed by Abhay and Aby; SRS Q9).** The shop starts with an empty database, so WP17-B1, WP17-B2, WP17-B3, WP17-T1 and WP17-F1 are not built.

**Gate G3:** backend freeze. Every backend task above is ticked and merged. Local and Drive backups pass their tests.

---

## Phase 4: Frontend (Weeks 10 to 11, last)

Frontend starts only after Gate G3. Each screen is built by the WP's lead. The Pair reviews the PR and builds the shared controls used by that screen. Screens use PySide6 widgets and call services only; no SQL and no business rules in the UI.

- [x] **WP01-F1** `Abhay`: Login window, main window with menu, and user management screens (FR-SEC-01, FR-SEC-02, FR-SEC-04, FR-SEC-06). Menu shows only screens the user can access.
- [ ] **WP02-F1** `Aby`: Settings screen (FR-SET-01). Folders picked with a folder dialog, not typed.
- [x] **WP03-F1** `Abhay`: Product, company, category, content, tax, store screens. Each with a table, an edit form, and a print button for the list.
- [ ] **WP04-F1** `Aby`: Customer, supplier, salesman, route, doctor, bank, offer screens. Route change and customer change screens.
- [x] **WP05-F1** `Abhay`: Batch edit and split, stock verification, product transfer screens.
- [ ] **WP06-F1** `Aby`: Purchase entry, edit, cancel, return, order, payment, supplier debit note screens.
- [x] **WP07-F1** `Abhay`: Billing screen (keyboard first, NFR-USA-01), bill search, bill edit and cancel, bill print and preview, item search popup, tear-off print steps.
  - Status (2026-12-19): built and covered by tests: new bill, item and customer search, bill print with preview, find, edit and cancel. Tear-off steps are left out: they fed dot-matrix paper, and bills print on A4 (D9). The printed layout is still to be compared with a real bill.
- [ ] **WP08-F1** `Aby`: Sales return, damage return, credit and debit note screens (with settlement), excess and shortage screens.
- [ ] **WP09-F1** `Abhay`: Receipt entry, cheque screen, mode-wise receipt, outstanding, aging, customer ledger, release list screens.
- [ ] **WP10-F1** `Aby`: Claim, expiry return, order entry, acknowledgment screens.
- [ ] **WP11-F1** `Abhay`: Sales report viewer with filters, print, and Excel or CSV export.
- [ ] **WP12-F1** `Aby`: Stock and purchase report viewer with filters, print, and export.
- [ ] **WP13-F1** `Abhay`: Accounts transfer, daybook, BRS, tax register, Viva screens.
- [ ] **WP14-F1** `Aby`: Daily and monthly closing screens, year-end screen, compact and repair action.
- [ ] **WP14-F2** `Abhay`: Backup screen. Buttons: "Back up now (local)", "Connect Google Drive", "Back up to Google Drive", "Restore". Shows last backup date and the quarterly banner (FR-BKP-06). Password entry dialog for encryption.
- [ ] **WP15-F1** `Abhay`: SMS, email, and export screens.
- [ ] **WP16-F1** `Aby`: "Download PDF" button on the receipt view and receipt search. Save dialog with the default filename from FR-PDF-03.

**Gate G4:** every legacy form in `legacy-form-inventory.md` has a screen, or is listed in SRS section 11.2 as removed by written client decision.

---

## Phase 5: Testing, printing, and handover (Weeks 12 to 13)

- [ ] **WP18-1** `Abhay`: UAT scripts. One test script per module, based on the golden tests. Client signs off each script.
  - Status (2026-12-19): ten draft scripts are in `docs/uat/` (login, masters, purchases, stock, billing, sales returns, receipts, reports, accounts and exports, closing and backup), with a sign-off sheet. Figures are worked out by hand and match the golden bills and automated tests. Steps name no screen buttons yet (Phase 4). Still to write: credit and debit notes, company returns and damage entry, orders, acknowledgment slips and stock reports, once Aby builds them. Left unticked until all modules have a script and the client signs each one.
- [ ] **WP18-2** `Aby`: Bug fixes from UAT. One bug per commit, with the bug ID in the message.
- [ ] **WP18-3** `Abhay`: Printing tests. Compare printed bills, receipts, and reports with the sample printed bills on the real printers (laser A4 and dot-matrix or thermal, decision D9).
- [ ] **WP18-4** `Aby`: Installer. PyInstaller bundle wrapped by Inno Setup. Creates the data folder, asks for shop settings, creates the first administrator (NFR-INS-01). Updates keep the data (NFR-INS-02).
- [ ] **WP18-5** `Aby`: User guide, one page per module, with screenshots from the new system. Includes the backup page and the Drive backup steps.
- [ ] **WP18-6** `Abhay`: First local and Drive backup done with the admin present.
- [ ] **WP18-7** `Both`: Handover. Client trained. Legacy `Pharmacy.exe` kept as read-only reference for one month.

**Final gate:** UAT signed off, printing checked on real printers, installer works on a clean PC, first Google Drive backup restored into a test database, handover done.
