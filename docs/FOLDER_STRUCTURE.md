# Folder structure

The GitHub repository root is the `NewApp` folder. Paths below are relative to that root. Every path named in `TRACKER.md` exists in this tree.

```
NewApp/
├── README.md                              How to start and the team workflow
├── CLAUDE.md                              Rules for AI-assisted work in this repo (read first; Claude)
├── AGENTS.md                              The same rules for Codex, plus what exists and what not to touch
├── pyproject.toml                         Tool settings only (ruff)
├── requirements.txt                       Runtime packages
├── requirements-dev.txt                   Runtime plus test, lint, and packaging tools
├── alembic.ini                            Alembic configuration (WP00-3)
├── .gitignore                             Keeps client data, binaries, and secrets out of git
├── .github/
│   └── workflows/
│       └── ci.yml                         ruff check, ruff format --check, pytest on every PR (WP00-4)
├── docs/
│   ├── SRS.md                             Software requirements specification
│   ├── TRACKER.md                         Phase-by-phase task tracker (ticked by owners)
│   ├── DECISIONS.md                       Open decisions for the owners and client, with the tasks they block
│   ├── HANDOFF.md                         Dated news and to-dos between the two developers (read after each pull)
│   ├── FOLDER_STRUCTURE.md                This file
│   ├── migration-map.md                   Legacy table and field to new table and column (WP17-B1)
│   ├── legacy-feature-documentation.md    Feature catalogue of the VB6 system (reference)
│   ├── legacy-form-inventory.md           All 167 legacy forms and 12 modules, mapped to WPs (reference)
│   ├── legacy-schema.md                   All 70 legacy tables, columns and types (reference)
│   └── user-guide/                        One page per module (WP18-5)
├── alembic/                               Migration environment (WP00-3)
│   ├── env.py
│   └── versions/                          One migration per WP, named wp<nn>_<name>.py
├── pharmacy/                              The application package
│   ├── __init__.py
│   ├── __main__.py                        Entry point: python -m pharmacy (WP00-2)
│   ├── common/                            Shared helpers with no database and no UI
│   │   ├── money.py                       Rupee amounts (Decimal) and rounding. The only place rounding happens (WP02-B3)
│   │   ├── rupees.py                      Amount in words, ported from RUPEES.bas (WP16-B2)
│   │   ├── dates.py                       Expiry month helpers (WP05-B1), financial year helpers (BR-13)
│   │   ├── errors.py                      Business error types shown to users in plain language
│   │   └── logging_setup.py               Log file in the data folder, rotated (WP01-B3)
│   ├── db/                                Database access layer (SQLAlchemy)
│   │   ├── engine.py                      Engine and session factory; SQLite pragmas (WP00-3)
│   │   ├── base.py                        Declarative base and shared column types
│   │   ├── unit_of_work.py                Save everything or nothing; used by every service (WP03-B2)
│   │   └── models/                        One file per area. Shared file: see rules below
│   │       ├── security.py                users, user_access, activity_log (WP1)
│   │       ├── settings.py                settings, counters (WP2)
│   │       ├── masters.py                 products, companies, parties, taxes, offers (WP3, WP4)
│   │       ├── stock.py                   batches, stock_movements, product_transfers (WP5)
│   │       ├── purchase.py                purchase headers, lines, returns, orders, payments (WP6)
│   │       ├── sales.py                   bills, lines, audit, returns, notes, excess, short, damage (WP7, WP8)
│   │       ├── receipts.py                receipts, receipt_bills, cheque_details (WP9)
│   │       ├── claims.py                  expiry claims and returns, orders, acknowledgment slips (WP10)
│   │       ├── accounts.py                ledger_entries, account_transfers (WP13)
│   │       └── backup.py                  backup_log (WP14)
│   ├── services/                          Business rules. No Qt imports. No SQL strings.
│   │   ├── security/
│   │   │   ├── passwords.py               PBKDF2 hashing (WP01-B2)
│   │   │   ├── auth.py                    Login, lockout, access checks (WP01-B2)
│   │   │   ├── users.py                   User management for administrators, first-run administrator (WP01-B2)
│   │   │   ├── activity.py                Activity log writer and viewer (WP01-B3)
│   │   │   └── permissions.py             require_administrator() (WP01-B3)
│   │   ├── settings.py                    Typed settings reader and defaults (WP02-B1)
│   │   ├── numbering.py                   Document number counters (WP02-B2)
│   │   ├── masters/                       products.py, companies.py, categories.py, contents.py, parties.py, stores.py, taxes.py, offers.py (WP3, WP4)
│   │   ├── stock/
│   │   │   ├── batches.py                 Create, list, edit, lock and split batches (WP05-B1, B4)
│   │   │   ├── allocation.py              FIFO batch allocation and expiry warning (WP05-B2)
│   │   │   ├── posting.py                 Stock posting in one transaction (WP05-B3)
│   │   │   ├── verification.py            Stock count and stock check (WP05-B4)
│   │   │   └── transfer.py                Move products to another company (WP05-B4)
│   │   ├── purchase/                      entry.py, returns.py, orders.py, payments.py (WP6)
│   │   ├── billing/
│   │   │   ├── calculator.py              Line and bill totals (WP07-B1)
│   │   │   ├── billing.py                 Save, edit, cancel (WP07-B2, WP07-B3)
│   │   │   ├── search.py                  Item, bill, receipt search; dummy bill (WP07-B4)
│   │   │   └── print_data.py              Data for GST invoice and copies (WP07-B5)
│   │   ├── returns/                       sales_returns.py, damage.py, credit_notes.py, debit_notes.py, excess_short.py (WP8)
│   │   ├── receipts/                      receipts.py, cheques.py, receivables.py, aging.py, release.py (WP9)
│   │   ├── claims/                        claims.py, expiry_return.py, orders.py, acknowledgments.py, damage.py (WP10)
│   │   ├── accounts/                      transfer.py, daybook.py, brs.py, viva.py (WP13)
│   │   ├── closing/                       daily.py, monthly.py, year_end.py, compact.py (WP14)
│   │   ├── backup/
│   │   │   ├── local.py                   Online backup API, local restore (WP14-B4)
│   │   │   ├── gdrive.py                  OAuth connect, token storage, upload, download (WP14-B5, WP14-B8)
│   │   │   ├── crypto.py                  Zip and AES encryption (WP14-B6)
│   │   │   └── reminder.py                Days since last Drive backup, retention (WP14-B7)
│   │   └── integrations/
│   │       ├── sms.py                     Queue and GSM modem adapter (WP15-B1)
│   │       ├── email.py                   smtplib sender (WP15-B2)
│   │       ├── exports.py                 Excel and CSV exports (WP15-B3)
│   │       ├── online_statement.py        Statement export (WP15-B4)
│   │       └── orderpro.py                Tab data CSV (WP15-B4)
│   ├── reports/                           Report queries, one file per group (WP11, WP12, WP13 tax)
│   │   ├── sales.py
│   │   ├── stock.py
│   │   ├── purchase.py
│   │   └── tax.py
│   ├── pdf/                               PDF generation with ReportLab (WP16)
│   │   └── receipt.py                     build_receipt_pdf(receipt_id) -> bytes (WP16-B1)
│   ├── migration/                         Legacy MDB reader and importer (WP17)
│   │   ├── mdb_reader.py                  pyodbc, read only
│   │   ├── importer.py                    Imports masters, stock, receivables, bill history
│   │   └── passwords.py                   Legacy cipher decode, once, then re-hash
│   └── ui/                                PySide6 frontend (Phase 4 only)
│       ├── app.py                         QApplication setup and DI wiring. Shared file
│       ├── main_window.py                 Shell and menu. Shared file
│       ├── common/                        Shared widgets: table model, search box, print preview, dialogs. Shared
│       ├── theme.py                       Colours and fonts
│       └── views/                         One package per module, named as in TRACKER.md
│           ├── security/
│           ├── settings/
│           ├── masters/
│           ├── stock/
│           ├── purchase/
│           ├── billing/
│           ├── returns/
│           ├── receipts/
│           ├── claims/
│           ├── reports/
│           ├── accounts/
│           ├── closing/
│           ├── backup/                    Backup screen (WP14-F2)
│           ├── integrations/
│           └── migration/
├── tests/                                 All automated tests (pytest)
│   ├── conftest.py                        Shared fixtures: temporary database, sample settings
│   ├── core/                              Unit tests for services and common helpers
│   ├── golden/                            Anonymised legacy fixtures: bills, receipts, stock (committed)
│   ├── reports/                           Report total tests
│   ├── pdf/                               PDF content tests (pypdf)
│   ├── backup/                            Local and Drive backup tests (Drive uses a fake client)
│   ├── migration/                         Migration tests on a small anonymised copy
│   └── ui/                                Light UI smoke tests (pytest-qt, optional)
├── scripts/
│   ├── export_golden.py                   Makes tests/golden/ from copies of the legacy databases (WP00-7)
│   ├── export_legacy_schema.py            Regenerates docs/legacy-schema.md from a copy of the .MDB (schema only)
│   └── reconcile.py                       Compares migrated totals with the legacy copy (WP17-T1)
└── tools/
    └── legacy-reference/                  Copies of legacy files for local testing. Not committed (ignored)
```

## Rules for this structure

1. **Layers.** `ui` calls `services`. `services` call `db` and `common`. `db` never calls `services` or `ui`. `common` imports nothing from the rest of `pharmacy`. Nothing in `services` imports PySide6.
2. **Where things go.** A new feature goes in the folder of its module. If a module needs a new folder, agree it in chat first.
3. **Shared files.** Only one developer edits a shared file at a time. Announce it in chat first and merge the same day. Shared files are:
   - `pharmacy/db/engine.py`
   - `pharmacy/db/base.py`
   - `alembic/env.py`
   - `pharmacy/ui/app.py`
   - `pharmacy/ui/main_window.py`
   - `pharmacy/ui/common/`
   - `pharmacy/common/`
   - `alembic/versions/` (create a new migration only after pulling `develop`; if two migrations clash, regenerate the later one on top of the newer one)
4. **Tests sit next to the code they test.** Each `pharmacy/services/<module>/` folder has a matching `tests/core/<module>/` folder.
5. **Nothing from the legacy folder goes into this repo.** No `.MDB`, `.exe`, `.rar`, `.zip`, `.frm`, or `.bas` file. Legacy copies go in `tools/legacy-reference/`, which git ignores. The golden fixtures in `tests/golden/` are anonymised before they are committed.
6. **Secrets.** `credentials.json` (Google OAuth client secret), `token.json`, `.env`, and any file with a real password are never committed. Google refresh tokens live in Windows Credential Manager.
7. **Data folder.** The database and backups are created in the data folder set in Settings (chosen on first run; suggested `Billing Software` on the first drive that is not the Windows drive, decision D8), never inside the repo.
