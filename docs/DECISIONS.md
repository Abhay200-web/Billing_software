# Open decisions

These are the things that still need a decision from the owners (Abhay and Aby) or from the client. Each one says which tasks it blocks. Detailed wording is in `SRS.md` section 11.

**Rule:** a task that is not blocked can start now. A blocked task waits until its decision is recorded in this file. Record the answer here, with the date, in the same commit as any doc change that depends on it.

---

## 1. Decide before Day 1

These block the first tasks in `TRACKER.md` ("Start here").

| # | Decision | Recommendation | Owner | Blocks | Answer | Date |
|---|---|---|---|---|---|---|
| D10 | Repo visibility | Private GitHub repo. Abhay creates it and adds Aby as collaborator | Abhay | WP00-1 | Private repo created by Abhay | 2026-12-07 |
| D6 | Python version | Python 3.11 64-bit (already installed on this PC) | Both | WP00-2 | Use Python 3.11 (64-bit) on both development PCs. | 2026-12-10 |
| D8 | Default data folder | On first run the app asks for the data folder, changeable in Settings | Both | WP00-3 (default value only) | Suggest `Billing Software` on the first drive that is not the Windows drive (`D:\Billing Software\` on the shop PC). Never named after the client. The path is worked out at run time, never written in code | 2026-12-10 |
| D13 | Legacy source copy on each dev PC | Copy the legacy source folder (`SPSURGICALS-ARANATTUKARA`, without the `.MDB` files) to a read-only folder on each dev PC, so Claude can read the forms when building a screen | Both | Frontend tasks (Phase 4) and WP13-B3 (BRS). Not needed for WP1 to WP4 | Open: Aby confirms he does not have the legacy source and asks Abhay to help provide and set up a read-only reference copy, excluding `.MDB` files and client data (HANDOFF B11). Abhay's own copy is not yet confirmed here. | 2026-12-13 (Aby's status) |
| D18 | Remember the chosen data folder | Keep its path outside the database so the app can find the database before opening it | Both | WP02-B1 | Approved by Abhay and Aby: save `data_folder` in `%LOCALAPPDATA%/Billing Software/config.json`. The database remains `billing.db` in the chosen folder. Paths are resolved at runtime. `BILLING_DATA_DIR` overrides the saved location for development. | 2026-12-12 |
| D19 | Document number series and financial years | Abhay proposes one bill series for cash and credit, restarting at 1 every 1 April | Both | WP02-B2, WP07-B2 and document services | Aby accepted Abhay's proposal on 2026-12-12: cash and credit share `bill`; every other document type has its own series. Plain integer numbers start at 1 per financial year (1 April to 31 March), persist across restarts, and cancelled committed numbers are never reused. Reserve numbers inside the document transaction; failed uncommitted reservations roll back. Document uniqueness includes financial year and series. Client/accountant confirmation requested by Abhay remains pending. | 2026-12-12 |

---

## 2. Decide before the blocked task starts

| # | Decision | Recommendation | Owner | Blocks | Answer | Date |
|---|---|---|---|---|---|---|
| D12 | Anonymisation rule for golden test data | Replace customer names, addresses, phones, GSTINs, emails with made-up values of the same shape. Keep amounts, dates, product codes, and quantities, because the tests need them | Abhay | WP00-7, WP05-T1, WP07-T1, WP09-T1 | Agreed as recommended. Old bills are used only as anonymised test examples, never as data in the new software (Q9) | 2026-12-11 |
| D2 | Backup password: who holds it | Admin keeps it in a password manager, plus a sealed written copy at the shop. Without it, Drive backups cannot be opened | Both, with the client | WP14-B6, WP14-B8 | The shop keeps the backup password written in their own book (or a book we give them) | 2026-12-10 |
| D3 | Google Cloud project owner | Create the project and OAuth "Desktop app" client ID with the shop's Google account if they have one. Share the client secret file privately, never through git | Abhay | WP14-B5 | Use the shop's own Gmail account. If they have none, we create one for them | 2026-12-10 |
| D5 | Number of Drive backups kept | 12 (setting in Settings, changeable) | Both | WP14-B7 | Approved by Aby and Abhay: keep the latest 12 Drive backups, configurable in Settings (HANDOFF B10). | 2026-12-13 |
| D9 | Printer and GSM modem models | Client to give the make and model of the thermal or dot-matrix printer, and the GSM modem if SMS is wanted | Both, with the client | WP15-B1, WP18-3 | Printer: an ordinary A4 colour printer. Everything prints on A4 through Windows printing; no dot-matrix or thermal layouts. GSM modem: not asked yet | 2026-12-10 (printer only) |
| D11 | PySide6 licence check | PySide6 is LGPL. Check the terms for a closed shop product before shipping | Abhay | WP18-4 (installer) | | |
| D7 | Installer approach | PyInstaller bundle, wrapped with Inno Setup | Aby | WP18-4 | Approved by Aby: use a PyInstaller bundle wrapped with Inno Setup. This records the installer approach; other installer prerequisites, including D11, remain separate. | 2026-12-13 |
| D14 | Login lockout and password length | 5 wrong passwords in a row lock the account until an administrator unlocks it. A correct login resets the count. The last active administrator is never locked. Passwords have at least 6 characters | Abhay | WP01-B2 | Agreed as recommended | 2026-12-10 |
| D15 | Store money in rupees or in paise | Whole paise (the earlier rule in these documents) | Abhay | WP02-B3, WP03-B1, and every task with a money column | **Rupees, not paise.** `Decimal` in Python, `Numeric(12, 2)` in the database: `125.50` means Rs 125.50. Never `float`, and no `_paise` columns. Round to 2 decimals through `money.py` before saving. Add up and compare calculated totals in Python, not in SQL | 2026-12-11 |
| D16 | VAT and CST codes in the tax master | Leave them out. The shop starts with an empty database (Q9), so there are no old periods to report. This year's legacy data has no VAT or CST in it | Abhay | WP03-B3, WP13-B4 | Left out. Also covers the VAT 5% and 14% report (FR-TAX-02). The client should confirm in writing | 2026-12-11 |
| D17 | Where bill tax is rounded | As the legacy printed bill: CGST and SGST are each rounded to 2 decimals on every line, then added up. The billing screen total and the first wording of BR-03 could differ from it by a paisa | Abhay | WP07-B1, WP07-T1 | Agreed as recommended. Confirmed by Aby on 2026-12-12. Checked on 842 legacy bills: every final amount matches. 12 bills differ by 2 paise before the whole-rupee rounding, because VB6 rounds an exact half paisa to the even number. Our rule stays half up | 2026-12-11 |
| D20 | Item search by salesman (FR-BIL-01, WP07-B4) | Do not build it. In the old program the salesman box on the billing form (`FRMBILLING`, filled from the customer's salesman) chooses who made the bill. It does not filter items, and `FrmSearchItem` has no salesman filter. Item search stays by code or name, company and supplier. The salesman is set on the bill, and sales reports already split by salesman. SRS FR-BIL-01 wording to be changed to match | Abhay | WP07-B4 | Agreed by Abhay as proposed. Client to confirm in writing (shop list). | 2026-12-18 |
| D21 | Bill format settings (FR-BIL-19, WP07-B5) | Do not build the column editor. The old `frmbillformat` was a line, column and length editor for dot-matrix text printing, and its code is commented out in the old program. Decision D9 says everything prints on A4 through Windows printing, so line and column positions mean nothing. Bills use one fixed A4 layout built from the shop details in Settings (FR-SET-01: name, address, GSTIN, licences, bank, logo). Changing the look later is a design change, not a setting. SRS FR-BIL-19 to be removed, with the client's written approval | Abhay | WP07-B5 | Agreed by Abhay as proposed. Client to confirm in writing (shop list). | 2026-12-18 |

---

## 3. Decide before go-live

| # | Decision | Recommendation | Owner | Blocks | Answer | Date |
|---|---|---|---|---|---|---|
| D1 | One PC, or several PCs at the same time | Start with one PC. SQLite is safe for one PC. Several PCs writing to one file over a network share can corrupt it. If several PCs are needed, one PC hosts the database (or move to a server database later) | Both, with the client (Q7) | Go-live setup. The database layer is kept behind SQLAlchemy, so the choice can be made later without a rewrite | One PC at go-live, maybe a second later. Keep all code portable (SQLAlchemy only, no SQLite-only features). If a second PC is added, move to a server database hosted on one PC; never share the SQLite file over the network | 2026-12-10 |
| D4 | Google consent screen set to "In production" | Yes, before go-live. In "Testing" mode the login expires after 7 days. Confirm Google's current rules when setting it up | Abhay | WP18 go-live | | |

---

## 4. Client questions

The full text of each question is in `SRS.md` section 11.2. Each one has a default. The build can proceed on the default. Send these to the client now. A changed answer is a change request.

| # | Question (short) | Default until answered | Blocks | Answer | Date |
|---|---|---|---|---|---|
| Q7 | How many PCs use the database at once? | One PC | D1 | One PC now; maybe a second PC later, so design with several PCs in mind | 2026-12-10 |
| Q9 | Which `.MDB` files are the real data? What are `XXDATAS*`, `START`, `OLD DATAS`, `1.MDB`? | Migrate only the financial-year files (SRS 6.3) | WP17-B2 | Client does not know. The new software starts with an empty database and the shop types in all data. No migration: WP17 is not needed (tracker change to agree with Aby). Opening stock and opening balance entry are needed instead | 2026-12-10 |
| Q1 | KFC is the Kerala Flood Cess (1%, ended 2021; printed as 0.00 on a 2025 bill). Is it still needed at all? | Flag set per BR-09 when cess setting is on | WP07-B2 | | |
| Q5 | Does billing block customers over the credit limit, or only warn? | Warn only | WP09-B4 | | |
| Q6 | Is the OrderPro handheld app in scope? | Only the CSV export | WP15-B4 | The OrderPro app is still in use. Keep its export | 2026-12-10 |
| Q8 | Which invoice fields are legally required? | Legacy GST invoice fields | WP07-B5, WP16-B1 | Bill seen on 2026-12-11. The data on it is the minimum we store: shop (name, address, phones, GSTIN, state code, 2 drug licences, bank, logo), customer (name, address, drug licence, GSTIN, state code), invoice number and date, lines (MFR, product, pack, HSN, batch, expiry, quantity, MRP, rate, GST %, amount, discount, CGST, SGST, total), GST summary per rate, cash discount, coin round, total, amount in words. The design will change later. Still open: what the law requires | |
| Q2 | Viva transfer: what is transferred, and to whom? | As the legacy code reads | WP13-B5 | Viva means money received by bank account transfer | 2026-12-10 |
| Q3 | E-Return: who receives `ESALES.XLS`, and in what format? | Generate the file, do not send | WP15-B3 | Client does not know. Not built for now; built later as a change request if the client asks | 2026-12-10 |
| Q4 | Release customers: what does release or hold mean? | Report list only | WP09-B4 | Release means the customer is removed; hold means the customer is put on hold. Exact behaviour to confirm when WP09-B4 starts. Old program, read 2026-12-13: a bill unpaid for the customer's allowed days stops billing until a password is typed; a manager's release lets it through once. Built as warn only (Abhay, 2026-12-13); confirm with the shop | 2026-12-10 |
| Q10 | Year-end: must OPENING and LM1 carry over exactly? Must old years stay readable? | Carry over exactly. Old years stay readable | WP14-B3, WP17 | | |
| Q11 | Due-bill check (`billduecheck.bas`): what does it check? | Warning list on the billing screen | WP09-B3 | Warn about the customer's bills that are due for payment | 2026-12-10 |
| Q12 | Form `MEDICAL`: what is it, and is it still used? | Not built | WP01 | Not used. Dropped | 2026-12-10 |
| Q13 | Leftover forms (Form1, Form3, CASH, Copy of frmreceiptentry, FrmCopy): remove? | Not built | Inventory | | |
| Q14 | Report `frmrptpurret` (title "BILLWISE SALES"): which report? | Billwise sales | WP11-B3 | Client does not know. Build it as the legacy app does | 2026-12-10 |
| Q15 | Receipt allocation: which bills does a receipt pay first? | Oldest first | WP09-B1 | Oldest bills first | 2026-12-10 |
| Q16 | Email: which SMTP account, and what is sent? | Settings field; send receipt and report PDFs when asked | WP15-B2 | The shop's own Gmail account. Bills and invoices are sent as PDF | 2026-12-10 |
| Q17 | Accounts package: format of the transfer file? | CSV: date, account code, debit, credit, narration | WP13-B1 | Client does not know. Build it as the legacy app does | 2026-12-10 |
| Q18 | Legacy duplicate modules: which behaviour is correct? | The copy the legacy forms call most | WP02, WP05 | Follow the newer copy of each duplicated module | 2026-12-10 |
| Q19 | Does the shop sell to customers outside Kerala (IGST)? | IGST is stored with each tax code, but bills charge CGST and SGST, as the legacy program does | WP07-B1 | | |
| Q20 | Is 12% GST still right for any product? Most medicines and medical items moved to 5% on 22 September 2025, but 273 legacy products still have 12% | Start with 0%, 5% and 18%. The shop can add 12% | Go-live (product entry) | | |
| Q21 | Cancelling a bill from an earlier day: cancel it, or make a credit note as the old program did (with a password)? | Cancel it; any day | WP07-B3, WP08-B3 | | |
| Q22 | Is a discount still given on a bill at the time of payment, as the old program allowed? | No discount at payment | WP09-B1 | | |
| Q23 | Opening balances: on what date are old unpaid bills taken, and do they need a due date? | Not decided; needed before balances are built | Opening balances | | |

---

## 5. Planning items (owners)

| # | Item | Owner | When |
|---|---|---|---|
| P1 | Re-estimate the tasks now that the stack is Python. Aby's backend load went up by about 2.5 days with the Google Drive backup | Both | End of Week 2 |
| P2 | Get the client's printed samples (bills, receipts, reports) as scans or photos, kept outside the repo | Abhay | Before WP18-3 (printing) |
| P3 | Decide who sends the client questions, and when the client must answer by | Abhay | Week 1 |

---

## How to close a decision

1. Write the answer in the **Answer** column, with the date.
2. If the answer changes a rule, update `SRS.md` (and its version number) in the same commit, and tick nothing that the change makes untrue.
3. If a task was waiting on it, the owner of that task can start it on the next pull.
4. If the answer is "no" to a feature, record it here and in `SRS.md` section 11.2, with the client's written approval.
