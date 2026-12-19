# Software Requirements Specification (SRS)
## Pharmacy and Surgical Distribution Billing System: rebuild

| Item | Value |
|---|---|
| Version | 2.15 (Python + SQLite; draft until client sign-off) |
| Date | 2026-12-12 |
| Developers | Abhay (Developer 1), Aby (Developer 2) |
| Client | Shop name to confirm (legacy settings say "SP Surgicals, Aranattukara" in the folder name) |
| Legacy system | `Pharmacy.exe`, VB6 + Microsoft Access (`.MDB`), 167 forms, 12 standard modules |
| Stack | Python 3.11, PySide6 (Qt) UI, SQLite with SQLAlchemy and Alembic |

Companion documents (all in `docs/`):
- `legacy-feature-documentation.md`: feature catalogue, business rules, known problems of the old system
- `legacy-form-inventory.md`: all 167 forms and 12 modules, mapped to work packages
- `legacy-schema.md`: all 70 legacy tables with columns and types (generated from the current `.MDB`)
- `TRACKER.md`: phase-by-phase task list, ticked by owners as work is merged
- `FOLDER_STRUCTURE.md`, `CLAUDE.md`: layout of the code and the rules for AI-assisted work

---

## 1. Introduction

### 1.1 Purpose
This document defines what the new system must do. It replaces the legacy VB6 application. Every feature of the legacy application must be present in the new system, unless the client removes it in writing (section 11.2). The new system adds two features: receipt PDF download (section 8) and backup to Google Drive (section 3.12).

### 1.2 Scope
In scope:
- Everything the legacy `Pharmacy.exe` does, listed in section 3.
- Import of existing data from the legacy `.MDB` files (read-only, from copies).
- New features: receipt PDF download, backup to Google Drive.

Out of scope for v1 unless the client confirms otherwise:
- The OrderPro handheld app (only the CSV exchange with it is in scope, FR-INT-06).
- Multi-branch operation, web or mobile access, online payments.

### 1.3 Definitions
| Term | Meaning |
|---|---|
| Batch | A stock lot of a product with its own batch number, expiry date, and rates |
| FIFO | First in, first out: batches are sold in order of entry date |
| GST | Goods and Services Tax (CGST, SGST, IGST) |
| CST | Central Sales Tax (legacy; not used in the new system, D16) |
| KFC | Kerala Flood Cess: 1% on items with 12% GST or more, when the customer has no valid 15-character GSTIN. It ended in 2021 (Q1) |
| Paise | The smallest unit of rupee (1 rupee = 100 paise). Money is stored in rupees with 2 decimals, not in paise (D15) |
| Financial year | 1 April to 31 March. One legacy database file per year |
| WP | Work package: a module of work in the tracker |
| LM1, LM2 | Last month's stock snapshots, rolled over at monthly close |
| TSTOCK | Total stock of a product across all batches |

### 1.4 References
- Legacy source: `REDIS\REDIS\SPSURGICALS-ARANATTUKARA\` (`Pharmacy.vbp`, forms and modules). Kept on the dev PC, not in the repo.
- Legacy binary: `REDIS\REDIS\Pharmacy.exe` (7,299,072 bytes; the same size as the copy inside `Pharmacy.zip`).
- Current legacy database: `REDIS\REDIS\DATAS.MDB` (financial year 2026-27, bills from 1 Apr 2026).

---

## 2. Overall description

### 2.1 Product perspective
A Windows desktop application for a pharmacy and surgical-goods distributor (stockist). It handles purchasing, batch-wise stock with expiry tracking, GST billing for cash and credit customers, returns and notes, receipts and receivables, reports, accounts transfer, day and month closing, and backup.

### 2.2 Users and roles
| Role | Access |
|---|---|
| Administrator | Everything, including user management, settings, closing, backup (local and Google Drive), activity log |
| Restricted user | Only the screens granted in the user-access table |

Every user has a username and a password. Passwords are never stored in a readable form (FR-SEC-03).

### 2.3 Operating environment
- Windows 10 or 11, 64-bit
- Python 3.11 runtime, bundled in the installer (the client does not install Python)
- SQLite database file, on the shop PC, in the data folder chosen on first run and kept in Settings (suggested: `Billing Software` on the first drive that is not the Windows drive, decision D8)
- An ordinary A4 printer (colour or laser) through Windows printing. No dot-matrix or thermal layouts (decision D9)
- GSM modem on a serial port, optional (SMS)
- Internet connection only for the Google Drive backup. All other features work offline.

Multi-PC use: SQLite is a single-file database. It is safe for one PC. Several PCs writing to one file over a network share is **not** safe. See decision D1 (section 11.1).

### 2.4 Design constraints
- **Money is stored in rupees with 2 decimals**, not in paise (decision D15): `Decimal` in Python, `Numeric(12, 2)` in the database, never `float`. Amounts are converted and rounded in one module, `pharmacy/common/money.py`, and only there (BR-03, BR-04). SQLite has no exact decimal type, so amounts are rounded to 2 decimals before saving, and calculated totals are added up and compared in Python, not in SQL. Otherwise float rounding would cause paisa differences (legacy problem 7).
- No drive letters or folder paths hardcoded in code. All paths come from Settings or the installer.
- Business rules live in the service layer, not in the Qt views (NFR-MNT-02).
- The legacy `.MDB` files are never modified. Migration reads copies only (NFR-DAT-04).
- All database access goes through SQLAlchemy. No SQL text built from user input (NFR-SEC-02).

### 2.5 Assumptions and dependencies
- The client provides the answers in section 11.2, or the default assumption in that table is used until they answer.
- The new software starts with an empty database. The shop types in all data; nothing is migrated from the `.MDB` files (decision Q9).
- The sample printed bills are used as visual references for printed layouts (printing is tested last).
- The legacy behaviour is correct unless the client says otherwise. Where the legacy code is buggy (feature doc section 7), the client decides.

---

## 3. Functional requirements

Each requirement has an ID. The prefix is the module. "Legacy" points to the form or module in `legacy-form-inventory.md`.

### 3.1 Security, users, and system (WP1, WP2)

| ID | Requirement | Legacy |
|---|---|---|
| FR-SEC-01 | The user logs in with username and password. Failed attempts are logged. Lockout and password length follow decision D14. | frmLogin, Logging.bas |
| FR-SEC-02 | Administrators see all screens. Restricted users see only the screens granted to them. | frmnewuser, frmOnewuser, FRMoUSER |
| FR-SEC-03 | Passwords are stored as salted hashes (PBKDF2-HMAC-SHA256, from Python's standard library `hashlib`). The legacy shift cipher is not used. | PublicFunction.bas (Encryptpassword, decryptpassword) |
| FR-SEC-04 | Administrators can create, edit, and deactivate users, and set the administrator flag and screen access. | frmnewuser, frmOnewuser |
| FR-SEC-05 | Every key action is written to the activity log: user, screen, action, date and time. | Logging.bas, frmViewActivityLog |
| FR-SEC-06 | Administrators can view and filter the activity log. | frmViewActivityLog |
| FR-SEC-07 | The user can log off and exit. | MDIPharma menu |
| FR-SEC-08 | About and Help screens show product name, version, and developer. Help includes the customer help screen. | frmAbout, FRM_CUSTOMERHELP |
| FR-SET-01 | Settings hold: shop name, three address lines, shop GSTIN, state code, two phone numbers, two drug licence numbers, bank name, bank account number, IFSC, logo (all printed on bills), printer mode, data folder, backup folder, export folder, short expiry warning days (default 90), urgent expiry warning days (default 30, not more than the short expiry days), cess flag, email server, port and address (the email password is kept in the Windows Credential Manager, not in the database). | PARAMETERMASTER, CONFIG |
| FR-SET-02 | Document numbers come from counters: one shared bill series for cash and credit, plus separate credit note, debit note, receipt, claim, payment, excess, shortage, supplier debit note and return series (D19). Plain integer numbers start at 1 each financial year and persist across restarts. Numbers never repeat within the same series and financial year; cancelled document numbers remain issued. | AUTOBILLNO, AUTOCRNO, RECPAUTO |
| FR-SET-03 | Find, Find Next, copy, and paste work in all data-entry screens. | frm_Find, FrmSearchItem |
| FR-SYS-01 | Compact and repair the database from the menu. (Legacy shows "Feature Not Available"; the new system must do it.) | MDIPharma menu |
| FR-SYS-02 | "Create tab data" exports pending credit bills (outstanding above Rs 5), customers and products to CSV for the OrderPro handheld app. "Remove pending orders" clears them. | Tab Options menu, FrmRemovePendingOrders |

### 3.2 Master data (WP3, WP4)

Every master has: add, edit, delete (only if not used), search, and a sorted printed list.

| ID | Master | Key fields | Legacy |
|---|---|---|---|
| FR-MST-01 | Product | code (company code + 4-digit item number, fixed after saving), name, company, tax code, HSN (4, 6 or 8 digits), MFR (printed on bills; the company's short name if left empty), packing, strip size. Optional: division, category, content, rack no, reorder level, no-expiry flag, low-margin tick (lists the product in the less-margin sales report), company's own code for the product. Latest MRP, purchase rate, sales rate and PTR are set by each purchase, not typed | frmproduct, listreports |
| FR-MST-02 | Company | code (001 to 999, fixed after saving), name, short name (printed on bills), place, address, phone, account code, group, FTP folder | frmcompany |
| FR-MST-03 | Division | number (1 to 39 within a company), name, FTP folder | DIVISIONMASTER |
| FR-MST-04 | Category | product category | frmcategory |
| FR-MST-05 | Content (generic) | generic or salt name linked to products | frmcontent |
| FR-MST-06 | Tax | code (fixed after saving), name, CGST, SGST and IGST rates. The user types one GST rate: CGST and SGST are half each, IGST is all of it. Two codes cannot have the same rate. Starts with 0%, 5% and 18%. No CST or VAT codes (D16) | frmtax |
| FR-MST-07 | Store | godown or store master | frmstoremaster |
| FR-MST-08 | Customer | code, name, address, place, area, route, salesman, phone, email, GSTIN, two drug licence numbers (printed on bills), CST and KGST numbers, credit limit, doctor link, release flag | frmcustomer, listreports |
| FR-MST-09 | Supplier | code, name, address, GSTIN, phones | frmsupplier |
| FR-MST-10 | Salesman | code, name, region or area | frmsalesman |
| FR-MST-11 | Route and area | route code and name | frmroute |
| FR-MST-12 | Route change and customer change | move customers between routes; rename a customer on a saved bill | frmRouteChange, FrmCustomerChange |
| FR-MST-13 | Doctor | doctor name and code | frmdoctor |
| FR-MST-14 | Bank | bank names for cheques and DDs | frmAddBank |
| FR-MST-15 | Account | ledger codes for accounts transfer | ACCMASTER |
| FR-MST-16 | Free offer | product-based free-quantity offers with dates and company | frmfreeoffer, FRMOFFER |

### 3.3 Purchase (WP5, WP6)

| ID | Requirement | Legacy |
|---|---|---|
| FR-PUR-01 | Purchase entry: supplier, supplier invoice number and date, product, batch, expiry, MRP, PTR or PRATE, quantity, free quantity, discount, tax, totals. Updates batch stock, product total and the product's latest prices. Each line is marked when a price differs from the last purchase (legacy MRPLOCK, PTRLOCK, PRATELOCK). | frmpurchase |
| FR-PUR-02 | Edit a purchase at master level and item level. | FrmEditPurchase, frmeditpurchaseitems, oFrmEditPurchaseItems |
| FR-PUR-03 | Cancel a purchase, reversing the stock. | frmpurchcancel, FrmPurcCancel |
| FR-PUR-04 | Purchase return to supplier, and its cancel. | frmpurchasereturn, FrmPurchaseReturnCancel |
| FR-PUR-05 | Purchase order to a company, with print. | frmporder |
| FR-PUR-06 | Supplier payment with cheque details. | FrmPurcPayment |
| FR-PUR-07 | Supplier debit note. | FrmSuppDbNote |
| FR-PUR-08 | Supplier outstanding list and supplier-wise purchase report. | FrmOutstand, frmrptspurchase |
| FR-PUR-09 | Split one batch into two. | frmBatchSplit |
| FR-PUR-10 | Edit batch details (expiry, rate). Locked batches cannot be edited. | frmbatchedit |
| FR-PUR-11 | Purchase return print copy. | frmdebitcopy |

### 3.4 Stock and inventory (WP5, WP12, WP15)

| ID | Requirement | Legacy |
|---|---|---|
| FR-STK-01 | Batch-wise stock with expiry dates. Each batch has its own MRP, rates, PTR, stock, locked flag, and entry date. | BATCHDETAILS |
| FR-STK-02 | Stock is allocated to sales in FIFO order by entry date, skipping locked and expired batches (BR-01). | frmbilling, PublicFunction.bas |
| FR-STK-03 | Stock verification: physical count against system count. The count corrects the stock at once, with the reason "Stock verification", and is refused if the stock changed after the count list was opened. Comparing with last year's data is not built yet: it needs the year-end files (FR-CLS-03). | frmStockVerification |
| FR-STK-04 | Product transfer moves a product, or all products of a company, to another company, with a log. As in the legacy program, the product gets a new code and its stock and old documents follow it. (The legacy "transfer check" checks account transfer, FR-ACC-02, not this.) | frmProductTransfer, FrmTransferCheck |
| FR-STK-05 | Reorder list: items under reorder level. New in this system: the legacy ReOrderStock recalculates stock from the batches, it does not list low stock. | |
| FR-STK-06 | Stock reports: register, ledger, closing register, stock and sales status, valuation by division, stock and sales summary. | frmrptstreg, frmrptstockled, frmrptstockreg, frmrptStockRegister, frmrptstval, frmstocksales, frmrptsalesrpt, frmrptprolist |
| FR-STK-07 | Batch reports: batch details, productwise batchwise. | FRMRPTBATCH, frmrptprodbatch |
| FR-STK-08 | Non-moving and short-expiry reports; short-expiry list; short items list. The expiry reports mark both warning levels of BR-02 (short and urgent). | frmrptnonmoving, frmrptshortexpiry, frmrptexpiry, frmrptshortitems |
| FR-STK-09 | Zero stock report and zero stock reset. | Form2 |
| FR-STK-10 | Company-wise and area-wise stock and sales upload (Excel or CSV). | FrmCompnaywiseAnalisysupload, FrmAreawiseupload |

### 3.5 Sales and billing (WP7, WP8, WP10)

| ID | Requirement | Legacy |
|---|---|---|
| FR-BIL-01 | Billing screen: search items by code or name, and by company or supplier. Item help popup. The salesman is chosen on the bill, not used to search items (D20). | FRMBILLING, FrmSearchItem |
| FR-BIL-02 | Line calculation and totals as in BR-03 and BR-04. | FRMBILLING |
| FR-BIL-03 | Automatic batch allocation (FIFO, BR-01). | FRMBILLING |
| FR-BIL-04 | Short-expiry warning when a batch expires within the warning period. Default answer is No (BR-02). | FRMBILLING |
| FR-BIL-05 | Cash bills are settled at billing. Credit bills stay open until receipts are allocated. Cash and credit bills use one shared number series per financial year (D19). A credit bill needs a customer record; a cash bill needs a customer record or a typed name. A bill that passes the customer's credit limit warns and can still be saved; a limit of 0 means none was set. | FRMBILLING |
| FR-BIL-06 | Customer, salesman, "supplied by", route, and delivery date on each bill. | FRMBILLING |
| FR-BIL-07 | Customer GSTIN check sets the KFC flag when the GSTIN is missing or not 15 characters (BR-09). | FRMBILLING, CESSEXIST |
| FR-BIL-08 | Apply credit notes and debit notes to a bill. | CREDITNOTE, DEBITNOTE |
| FR-BIL-09 | Bank charges, cash received, net amount, and rounding (COINROUND). | FRMBILLING |
| FR-BIL-10 | Retail and wholesale rate modes. The entered rate can be used as is. | ChkRetail, SameRate |
| FR-BIL-11 | Neethi flag and exoffer (offer applied) flag. | FRMBILLING |
| FR-BIL-12 | Pending bills, all bills, select bill, and previous bills views. | FRMBILLING |
| FR-BIL-13 | Edit a saved bill. The original rows are kept as an audit copy before the change (BR-08). | FRMEDITBILLING |
| FR-BIL-14 | Cancel a bill and reverse its stock. | frmbillcancel |
| FR-BIL-15 | Bill search and receipt search. | FrmBillSearch |
| FR-BIL-16 | Dummy (training) bill that does not change stock. | DummyBill.bas |
| FR-BIL-17 | Bill copies and prints: GST invoice, simple bill, invoice copy, bill copy, order copy, claim copy, excess and short copies, receipt copy. Amounts in words. | frmbillcopy, frminvcopy, PrintInvoice, GSTBILLFORM |
| FR-BIL-18 | Tear-off printing: prints, asks the user to tear, then continues. | MnuTear_Click, ADV.BAT, REV.BAT |
| FR-BIL-19 | Removed (D21): the old bill format screen only set text columns for dot-matrix printing and did nothing. Bills print on A4 from one fixed layout using the shop details in Settings. Client to confirm in writing. | frmbillformat |
| FR-RET-01 | Sales return linked to the original bill; stock goes back in. | frmsalesreturn |
| FR-RET-02 | Damage, expiry, or breakage return. | FrmsalesreturnD |
| FR-RET-03 | Credit note: create, edit, cancel, copy. Settle against bills. Adjust to bills. | Frmcreditnote, FrmEditCreditnote, frmcreditcancel, frmcreditcopy, frmcreditsettle, frmcreditsettleR, frmcrnadj |
| FR-RET-04 | Debit note: create, cancel, copy, settle. | frmdebitnote, frmdebitcancel, frmdebitcopy, frmdebitsettle, frmdebitsettleR |
| FR-RET-05 | Excess and shortage entries, with copies. | frmexcess, frmshort, frmexcesscopy, frmshortcopy |
| FR-RET-06 | Damage entry. | frmdmgentry |
| FR-CLM-01 | Expiry claim to company: enter, adjust, cancel, copy. Claim numbers from the claim counter. | FrmClaim, FrmClaimAdj, FrmClaimCopy |
| FR-CLM-02 | Expiry return to company: enter, cancel, report. | FrmRetToCompany, FrmGReturnCancel |
| FR-ORD-01 | Customer order entry grouped by company: enter, copy, cancel, remove pending orders. | frmcompanywiseorder, frmocopy, frmordercopy, FrmRemovePendingOrders |
| FR-ACK-01 | Acknowledgment slips for field staff: issue, collect and return, returned-slip list, issue report. | FrmAckIssue, frmackreturn, FrmBillNos, frmrptackissue |
| FR-CUS-01 | Customer change on a saved bill (see FR-MST-12). | FrmCustomerChange |

### 3.6 Receipts and collections (WP9)

| ID | Requirement | Legacy |
|---|---|---|
| FR-RCP-01 | Receipt entry from a customer: cash, cheque, or DD. Cheque number, date, bank, and bank code recorded. Receipt linked to the bills paid. | frmreceiptentry, frmreceiptentry1 |
| FR-RCP-02 | Bank charges on a receipt. | frmreceiptentry |
| FR-RCP-03 | Receipt cancel and receipt copy. | frmreceiptcancel, FrmRecpCopy |
| FR-RCP-04 | Mode-wise receipt totals. | FrmModewiseReceipt |
| FR-RCP-05 | Cheque cleared-date update. Not-deposited cheques report. | FrmRptnotdeposited |
| FR-RCP-06 | Receipt ledger, receipt details, and payment entry report. | frmrptreceipt, FrmRptPayment |
| FR-RCP-07 | Download receipt as PDF (section 8). | new |

### 3.7 Receivables and outstanding (WP9)

| ID | Requirement | Legacy |
|---|---|---|
| FR-REC-01 | Customers with outstanding balances. | frmoutstanding |
| FR-REC-02 | Aging buckets: 35, 60, 90, and over 90 days. | frmAgewiseOutstanding |
| FR-REC-03 | Customer ledger: every bill, receipt, and credit or debit note for one customer. | FrmRptCustomerLedger |
| FR-REC-04 | Release customers: customers released for credit or on hold. The rule is decision Q4. | FrmRptRelease |
| FR-REC-05 | Credit limit check at billing. Whether billing is blocked is decision Q5. | CLIMIT |

### 3.8 Accounts and tax (WP13)

| ID | Requirement | Legacy |
|---|---|---|
| FR-ACC-01 | Accounts transfer: post the period's sales, purchases, receipts, and returns as ledger entries for the accounts package. Export format is decision Q17. | FRMACTR, accounts.exe, ACC.MDB |
| FR-ACC-02 | Check account transfer: verify the posted entries. | FrmTransferCheck |
| FR-ACC-03 | Temporary daybook for a date range. | FrmTmpDaybook |
| FR-ACC-04 | Bank reconciliation (BRS). Behaviour to confirm from legacy. | FRMBRS |
| FR-ACC-05 | Viva transfer: for a date, writes one company's products with pieces bought, pieces sold (less returns) and stock, from the stock history instead of the old T1 and T2 counters. Purpose is decision Q2. | FrmViva |
| FR-TAX-01 | Sales register (sales tax), taxable purchases, taxwise purchases, taxable sales, less-discount items sales, complete taxable purchase. | frmrptsalesledST, frmrpttaxable, FrmRptTxblePurc |
| FR-TAX-02 | Not built (D16): VAT 5% and 14% split for old periods. The new system has no old periods. | TAXMASTER (VAT5, VAT14) |
| FR-TAX-03 | Discount report (discount details). | FrmRptDiscount |

### 3.9 Reports (WP11, WP12)

All reports can be previewed on screen, printed, and exported to Excel or CSV, unless the legacy report had only one output.

Sales reports (WP11):
- Billwise sales, cash and credit sales, sales register, sales ledger, daily sales ledger
- Company-wise sales and average sales, customer-wise sales, customer-wise sales summary, customer-wise product-wise sales, company-wise customer-wise sales (Excel)
- Regionwise and salesman-wise sales, salesman item sales
- Less-margin product sales (the products ticked "low margin"; the legacy program marked them by starting the name with "/"), credit-note adjusted bills, notewise sales return, sales return register and ledger, sales report
- Billed items details; "More reports" and "Summary reports" menu pages
- The report in `frmrptpurret` (title "BILLWISE SALES"): decision Q14

Stock, purchase, and free-offer reports (WP12):
- Purchase register, purchase ledger, purchase return ledger, purchase/sales/stock report, supplier-wise purchase, sales-purchase-stock report
- Free offers, free comparison, free ledger, customer-wise free offers
- Excess ledger, shortage ledger
- Stock list, product list, division totals

Receipt reports: see FR-RCP-06. Printed master lists: see the listreports module in `legacy-form-inventory.md`.

### 3.10 Closing and period control (WP14)

| ID | Requirement | Legacy |
|---|---|---|
| FR-CLS-01 | Daily sales closing: shows the bill date, allows change to system date, closes the day's sales, and runs a local backup. | FrmSalesClosing, back.bat |
| FR-CLS-02 | Monthly closing: LM2 ← LM1, LM1 ← OPENING, OPENING ← STOCK, LMSALE ← SALES; stamps the close date. | mnumonthclose_Click, CONFIG.CLDATE |
| FR-CLS-03 | Year-end: one database per financial year (April to March). Opening stock carries over. Old years stay readable (decision Q10). | DATAS.MDB per year |

### 3.11 Integrations and exports (WP15)

| ID | Requirement | Legacy |
|---|---|---|
| FR-INT-01 | SMS on receipt through a GSM modem on a serial port (pyserial), or through an SMS API. Queued, with retry: 3 tries, then marked failed, and it can be sent again by hand. The number is a 10 digit mobile number, with or without +91. | frmsms, FrmSmsSend, MSComm |
| FR-INT-02 | Email sending through SMTP (Python `smtplib`). The legacy menu item has no code, so this is new work. | MnuSendEmail_Click, easendmail.exe |
| FR-INT-03 | E-Return: sales extract for a date range to an Excel file (openpyxl). Recipient and format: decision Q3. | FrmEReturn, ESALES.XLS |
| FR-INT-04 | Online statement export. | MnuOnline_Click, DATAEXPORT.exe |
| FR-INT-05 | Company-wise customer-wise Excel file. | FRMCOMPANYWISECUSTOMERWISEEXCEL |
| FR-INT-06 | Tab data CSV exchange with OrderPro (PendingBills.CSV, CustomerDatas.CSV, ProductDatas.CSV). In scope only if decision Q6 says so. | Tab Options |
| FR-INT-07 | Printers: laser A4 and dot-matrix or small printer modes; tear-off printing. | PRINTLAZERBILL, PRINTERSMALL |

### 3.12 Backup and restore (WP14) — NEW

Backup protects the whole shop's data. Two destinations: a local folder (always available) and the admin's Google Drive (on demand, and reminded every three months).

| ID | Requirement |
|---|---|
| FR-BKP-01 | **Local backup:** one click, plus the automatic backup at daily closing (FR-CLS-01). Saves to the backup folder in Settings. |
| FR-BKP-02 | **Consistent copy:** the backup uses SQLite's online backup API, so it is correct even while the app is running. A plain file copy is not used. |
| FR-BKP-03 | **Google Drive connect:** the administrator clicks "Connect Google Drive". The app opens the Google sign-in page in the browser (OAuth 2.0, "installed application" flow). The app never sees the Google password. |
| FR-BKP-04 | **Permission scope:** the app requests only the `drive.file` scope, so it can see only the files it created. |
| FR-BKP-05 | **Back up to Google Drive:** one button. The backup is zipped, encrypted with a password chosen by the administrator (AES, via the `cryptography` package), then uploaded to a folder named `PharmacyBackups` in the admin's Drive. |
| FR-BKP-06 | **Quarterly reminder:** if 90 days have passed since the last successful Drive backup, a banner appears on the main screen: "Last Google Drive backup was on <date>. Back up now?". The banner has a button that opens the backup screen. If there has never been a Drive backup, the banner says "No Google Drive backup yet. Back up now?". |
| FR-BKP-07 | **Restore:** the administrator selects a backup from Drive (or a local file), enters the password, and restores. The current database is kept as a copy before restore. Restore needs a restart. |
| FR-BKP-08 | **Retention:** the app keeps the latest 12 Drive backups and deletes older ones, only those it created. Number is a setting. |
| FR-BKP-09 | **Credentials:** the Google refresh token is stored in Windows Credential Manager (via the `keyring` package). The client secret file (`credentials.json`) is never committed to git. |
| FR-BKP-10 | **Failure handling:** if the upload fails (no internet, token expired), the app shows the reason in plain language and keeps the local backup. The failed attempt is written to the activity log. |

Important for the client: the backup password is required for restore. If it is lost, the Drive backup cannot be opened. See decision D2 (section 11.1).

---

## 4. Business rules

| ID | Rule | Source |
|---|---|---|
| BR-01 | FIFO batch allocation: batches with stock > 0, not locked, not expired (or with no expiry), oldest entry date first. A batch can be sold up to and including its expiry date. The paid quantity is filled before the free quantity. A batch picked by the user is used first, and the oldest stock covers the rest. Each batch becomes its own bill line. If there is not enough stock, the sale is refused. Stock is reduced from the batch that was selected. | Legacy 4.1 |
| BR-02 | If a batch **being sold** expires within the warning period (Settings, default 90 days), ask "Short expiry continue?". If it expires within the urgent period (Settings, default 30 days), give a stronger warning. Default answer is No for both. | Legacy 4.2 (changed 2026-12-11: the legacy program warned about any batch of the item, even one not being sold or already expired; 30-day warning added 2026-12-12, asked by Aby and agreed by Abhay; made a setting the same day, confirmed by Aby) |
| BR-03 | Line: taxable = quantity × rate; minus item discount % (rounded to 2 decimals); minus line discount % (rounded to 2 decimals); CGST = taxable × CGST% / 100 and SGST = taxable × SGST% / 100, each rounded to 2 decimals on its own; tax = CGST + SGST (D17). | Legacy 4.3 |
| BR-04 | Bill: total = sum of taxable values; amount = taxable + tax; net = amount − bill discount, rounded to a whole rupee with 50 paise going up. The rounding is kept and shown on its own (FR-BIL-09). Free items have no value and no tax. | Legacy 4.4; rounding and free items confirmed on all 842 legacy bills of April 2025 to December 2026 |
| BR-05 | Stock on sale: quantity + free quantity is deducted from batch stock, and the product total is updated. Every stock change goes through stock posting, which checks the stock again when the document is saved, refuses the whole document if any batch would go below zero, and writes the stock history (`stock_movements`). History rows are never edited or deleted: cancelling a document adds the opposite rows. | Legacy 4.5 |
| BR-06 | Cash bills are settled at billing (SETTLED = Y, AMOUNTR = net). Credit bills stay open until receipts are allocated. | Legacy 4.6 |
| BR-07 | All document numbers come from counters, never from a manual count or from the maximum existing number. Reserve the number in the document's transaction; failed uncommitted work rolls back the reservation. Never decrement a counter or reuse a cancelled committed document's number (D19). | Legacy 4.7 |
| BR-08 | Before a bill is edited, its rows are copied to the edit-audit tables. | Legacy 4.8 |
| BR-09 | A customer with no GSTIN, or a GSTIN not 15 characters long, gets the KFC flag on the bill. The check runs only if the cess setting is on. | Legacy 4.9 |
| BR-10 | Monthly rollover: LM2 ← LM1, LM1 ← OPENING, OPENING ← STOCK, LMSALE ← SALES. | Legacy 4.10 |
| BR-11 | Credit limit and release: enforcement is decision Q5. | Legacy 4.11 |
| BR-12 | Rounding: money is rounded only at the defined points (BR-03, BR-04). Totals never differ by a paisa because of intermediate rounding. | Legacy 7.7 (fixed) |
| BR-13 | Financial year runs 1 April to 31 March. Bill, receipt, and report date ranges use this. Number counters are keyed by the document date's financial-year start year. A new year's series starts at 1 without deleting or resetting the old year's counter (D19). | Legacy file layout (section 6.3) |

---

## 5. Non-functional requirements

| ID | Category | Requirement |
|---|---|---|
| NFR-PRF-01 | Performance | Billing: a bill with 30 lines saves in under 2 seconds on a typical shop PC. |
| NFR-PRF-02 | Performance | Product or customer search returns in under 1 second with 20,000 products. |
| NFR-PRF-03 | Performance | Startup to login screen in under 5 seconds. |
| NFR-REL-01 | Reliability | A bill, receipt, or stock change either completes fully or is not saved (database transactions). |
| NFR-REL-02 | Reliability | Document numbers never repeat within a series and financial year (FR-SET-02). Two screens saving at once cannot take the same number in that series/year. |
| NFR-REL-03 | Reliability | Automatic local backup at daily closing; restore tested at each release. |
| NFR-SEC-01 | Security | Passwords are hashed (FR-SEC-03). Google credentials and the backup password are never stored in the repo or in plain text. |
| NFR-SEC-02 | Security | All database access through SQLAlchemy with bound parameters. No SQL built by joining user input (legacy problem 6). |
| NFR-SEC-03 | Security | Every key action is logged (FR-SEC-05). |
| NFR-SEC-04 | Security | Backups are encrypted before they leave the PC (FR-BKP-05). |
| NFR-USA-01 | Usability | Billing can be done from the keyboard only (Enter moves to the next field, F-keys for common actions). |
| NFR-USA-02 | Usability | Every screen has the same layout: menu on the left, data table, action buttons at the bottom. |
| NFR-USA-03 | Usability | Error messages say what went wrong and what to do next, in plain English. |
| NFR-DAT-01 | Data | Schema is versioned with Alembic migrations. Upgrades keep the data. |
| NFR-DAT-02 | Data | Money is stored in rupees with 2 decimals, and converted and rounded only in `pharmacy/common/money.py` (section 2.4, D15). |
| NFR-DAT-03 | Data | Dates stored as ISO dates (YYYY-MM-DD). Times in local shop time. |
| NFR-DAT-04 | Data | Legacy `.MDB` files are read only, from copies. The migration tool never writes to them. |
| NFR-MNT-01 | Maintenance | No hardcoded drive letters or paths. All paths come from Settings. |
| NFR-MNT-02 | Maintenance | Business rules live in `pharmacy/services/`. Qt views contain no business rules and no SQL. |
| NFR-MNT-03 | Maintenance | Each business rule has at least one automated test (pytest). |
| NFR-MNT-04 | Maintenance | Code is formatted with `ruff format` and checked with `ruff check`. Both run in CI. |
| NFR-INS-01 | Installation | The installer (PyInstaller bundle, wrapped in an installer) creates the database, asks for shop settings, and creates the first administrator. |
| NFR-INS-02 | Installation | Updates keep the data (Alembic migrations run automatically at start). |
| NFR-LIC-01 | Licensing | All libraries are open source with permissive licences (PySide6 is LGPL; confirm the chosen distribution terms before release). |

---

## 6. Data requirements

### 6.1 Storage
- One SQLite database file, in the data folder set in Settings.
- SQLite settings on every connection: foreign keys on, WAL journal mode (so the backup and the app can run together).
- Money: rupees, in `Numeric(12, 2)` columns with plain names such as `mrp` (D15).
- Dates: `DATE` (ISO text). Date-times: UTC is not used; local shop time stored as text `YYYY-MM-DD HH:MM:SS`.

### 6.2 New schema (summary)

| Area | Tables (new names) |
|---|---|
| Security | users, user_access, activity_log |
| Settings | settings, counters |
| Masters | products, companies, divisions, categories, contents, taxes, stores, customers, suppliers, salesmen, routes, doctors, banks, accounts, free_offers |
| Stock | batches, stock_movements, product_transfers |
| Purchase | purchase_headers, purchase_lines, purchase_returns, purchase_orders, supplier_payments, supplier_debit_notes |
| Sales | bills, bill_lines, bill_edit_audit, sales_returns, credit_notes, credit_settlements, debit_notes, debit_settlements, excess_entries, short_entries, damage_entries |
| Receipts | receipts, receipt_bills, cheque_details |
| Claims and orders | expiry_claims, expiry_returns, customer_orders, acknowledgment_slips |
| Accounts | ledger_entries, account_transfers |
| Backup | backup_log |

The full legacy table and column list is in `legacy-schema.md`. The table-by-table mapping is written in WP17-B1 (`docs/migration-map.md`).

### 6.3 Legacy data files (reference only)
These files are not migrated (decision Q9): the new software starts empty. They are read, from copies, only to understand behaviour and to make anonymised test examples (WP00-7).

The current year is `REDIS\REDIS\DATAS.MDB`. Financial years are in separate files:

| File | Period (from bill dates) | Bills |
|---|---|---|
| `REDIS\REDIS\DATAS.MDB` | 1 Apr 2026 to 2 Dec 2026 | 370 |
| `REDIS\31-03-2026\DATAS.MDB` (also `REDIS\OLDDATAS.MDB`) | 1 Apr 2025 to 30 Mar 2026 | 474 |
| `REDIS\20242025 DATAS.MDB` | 1 Apr 2024 to 31 Mar 2025 | 455 |
| `REDIS\31032024\DATAS.MDB` | 1 Apr 2023 to 28 Mar 2024 | 491 |
| `REDIS\31032023\DATAS.MDB` | 1 Apr 2022 to 23 Mar 2023 | 524 |

Other copies (`XXDATAS*`, `START`, `OLD DATAS`, `1.MDB`) are small, empty, or test files. Their use is decision Q9 (section 11.2). `ACC.MDB` is needed for the accounts feature (WP13).

---

## 7. External interfaces

| Interface | Type | Library | Notes |
|---|---|---|---|
| Laser A4 printer | Windows printer | PySide6 printing (QPrinter) | Tested last |
| Dot-matrix or thermal printer | ESC/POS or raw text | pyserial or win32print | Model is decision D9 |
| GSM modem | Serial port (COM) | pyserial | Port and baud rate in Settings |
| SMTP server | Network | smtplib (standard library) | Server details in Settings |
| Google Drive | Internet, OAuth 2.0 | google-api-python-client, google-auth-oauthlib | Scope `drive.file` only |
| Windows Credential Manager | OS | keyring | Stores the Google refresh token |
| Legacy database | Access file (`.MDB`) | pyodbc with the Microsoft Access driver (64-bit) | Read only, migration only |
| Excel and CSV | File | openpyxl, csv | Output folder from Settings |
| Accounts package | File | csv or openpyxl | Format is decision Q17 |

---

## 8. New feature: receipt PDF download

| ID | Requirement |
|---|---|
| FR-PDF-01 | The receipt view and the receipt search result have a "Download PDF" button. |
| FR-PDF-02 | The PDF contains: shop name, address, GSTIN, drug licence numbers (from Settings); receipt number and date; customer name; payment mode, with cheque or DD number, date, and bank; bills being settled with their amounts; total amount; amount in words; printed-by user and time; footer. |
| FR-PDF-03 | The save dialog suggests the filename `Receipt_<number>_<yyyy-mm-dd>.pdf`. The user picks the folder. |
| FR-PDF-04 | The same generator is used to print the receipt, so printed and PDF copies always match. |
| FR-PDF-05 | Acceptance: every total in the PDF matches the database; the PDF opens in any PDF reader; works offline. |

Library: ReportLab (open source, BSD licence). Layout reference: the legacy "receipt copy" print (FrmRecpCopy). The client confirms the layout after the first draft (decision Q8 covers the required fields).

---

## 9. Acceptance and testing

1. **Golden tests:** at least 20 bills, 10 receipts, and the stock of 5 products taken from the legacy database copy. The new system must produce the same totals, stock, and balances. The data is in `tests/golden/` as anonymised fixtures (customer names replaced).
2. **Report tests:** for a chosen period, every report total matches the legacy total, or a difference is explained and signed off by the client.
3. **Migration tests:** row counts and key totals match for every migrated table (WP17).
4. **Backup tests:** a local backup restores into an empty database with the same totals. A Drive backup uploads, downloads, decrypts, and restores in a test account.
5. **UAT:** the client runs the test scripts (Week 12). Each failure is logged and fixed before go-live.
6. **Feature checklist:** every legacy form in `legacy-form-inventory.md` is built and tested, or listed in section 11.2 as removed by written client decision.

A feature is "done" only when its tests pass and the Pair has approved its PR.

---

## 10. Risks

| Risk | Impact | Mitigation |
|---|---|---|
| Client answers are late | Billing rules get guessed | Assumption marked in section 11.2; affected WPs can proceed on the assumption |
| Several PCs write to one SQLite file | Database corruption | Decision D1. Single-PC use is safe. Multi-PC needs a server database |
| Legacy behaviour is wrong in places | New system copies bugs | Client decides each case; logged in section 11.2 |
| Money rounding differs from legacy | Totals do not match | Golden tests that compare totals to the paisa; BR-12 |
| Google OAuth in "Testing" mode | Login expires after 7 days | Set the consent screen to "In production" before go-live (D4) |
| Backup password lost | Drive backups unreadable | Written handover; see D2 |
| Estimates too low for about 150 screens | Schedule slips | Re-estimate end of Week 2; scope cuts only with client sign-off |
| Access driver bitness | Migration cannot open `.MDB` | Use 64-bit Python with the 64-bit Access driver (checked: both present) |
| Two devs edit the same file | Merge conflicts | Shared-file rule in CLAUDE.md and FOLDER_STRUCTURE.md; one PR per WP |

---

## 11. Decisions

The owner-facing list, with the tasks each item blocks, is `docs/DECISIONS.md`. The tables below are the detailed text.

### 11.1 Internal decisions (Abhay and Aby)

| # | Decision | Recommendation | Status |
|---|---|---|---|
| D1 | Single PC or several PCs | Start with one PC (SQLite is safe there). If several PCs are needed, one PC runs the app as the database host, or move to a server database later | Decided 2026-12-10: one PC at go-live; code kept portable for a server database if a second PC is added |
| D2 | Backup password: who holds it, and how it is handed over | Admin keeps it in a password manager and a sealed note at the shop. Losing it means the Drive backup cannot be opened | Decided 2026-12-10: written in the shop's own book |
| D3 | Google Cloud project owner | One developer creates the project and OAuth client, using the shop's own Google account if possible, and shares the client ID file securely | Decided 2026-12-10: the shop's Gmail account (we create one if needed) |
| D4 | Google consent screen: "In production" | Yes, set before go-live, to avoid 7-day token expiry | Open (confirm Google's current rules at setup) |
| D5 | Backup retention | Keep the latest 12 Drive backups (FR-BKP-08) | Open |
| D6 | Python version | 3.11 (installed here; matches the bundled runtime) | Proposed |
| D7 | Installer approach | PyInstaller bundle, wrapped by Inno Setup | Proposed |
| D8 | Default data folder | Asked on first run. Suggested: `Billing Software` on the first drive that is not the Windows drive (`D:\Billing Software\` on the shop PC). Never the client's name | Decided 2026-12-10 |
| D18 | Remember the data folder | Save the chosen path outside the database in `%LOCALAPPDATA%/Billing Software/config.json`, resolved at runtime. `billing.db` stays inside the chosen data folder. Development override: `BILLING_DATA_DIR`. The running database is not moved by changing this file. | Decided by both developers 2026-12-12 |
| D19 | Number series and financial-year restart | Cash/credit share one bill series; all other document types have separate series. Start at 1 each 1 April; plain integers; persist across restarts; never reuse cancelled committed numbers. Reserve inside the document transaction. | Agreed by the developers 2026-12-12; client/accountant confirmation pending |
| D9 | Printer and modem models | Needed before WP15 and the final printing tests | Printer decided 2026-12-10: ordinary A4 colour printer. Modem open |
| D10 | Repo visibility | Private GitHub repo. GitHub Actions free tier is enough | Decided 2026-12-07 |
| D11 | PySide6 licence (LGPL) | Confirm the distribution terms are acceptable for a closed shop product | Open |
| D14 | Login lockout and password length | 5 wrong passwords in a row lock the account until an administrator unlocks it. A correct login resets the count. The last active administrator is never locked. Passwords have at least 6 characters | Decided 2026-12-10 |
| D15 | Store money in rupees or in paise | Rupees with 2 decimals: `Decimal` in Python, `Numeric(12, 2)` in the database. Never `float`, never whole paise | Decided 2026-12-11 |
| D16 | VAT and CST codes in the tax master | Leave them out: the shop starts with an empty database (Q9), so there are no old periods | Decided 2026-12-11; client to confirm in writing |
| D17 | Where bill tax is rounded | CGST and SGST are each rounded to 2 decimals on every line, as on the legacy printed bill (BR-03) | Decided 2026-12-11 |

### 11.2 Client questions

Each question has a default assumption. The build proceeds on the default until the client answers. A changed answer is a change request (section 12).

| # | Question | Default until answered | Affects | Answer | Status |
|---|---|---|---|---|---|
| Q1 | KFC flag: it is the Kerala Flood Cess (1%, ended 2021; printed as 0.00 on a 2025 bill). Is it still needed at all? | Flag set per BR-09 when cess setting is on | WP7 | | Open |
| Q2 | Viva transfer: what is transferred and to whom | Build as legacy code reads (reset T1/T2 counters, report) | WP13 | Money received by bank account transfer | Answered 2026-12-10 |
| Q3 | E-Return: who receives `ESALES.XLS`, and what format | Generate the file; no sending | WP15 | Client does not know. Not built for now; a change request if asked | Deferred 2026-12-10 |
| Q4 | Release customers: meaning of release or hold | Report list only; no billing block | WP9 | Release removes the customer; hold puts the customer on hold. Details to confirm at WP09-B4 | Answered 2026-12-10 |
| Q5 | Credit limit: does billing block a customer over the limit | Warn only, do not block | WP7, WP9 | | Open |
| Q6 | OrderPro handheld app: in scope or kept as-is | Keep the CSV export only (FR-SYS-02, FR-INT-06) | WP15 | Still in use; keep the export | Answered 2026-12-10 |
| Q7 | How many PCs use the database at the same time | One PC | WP0, D1 | One PC now, maybe a second later | Answered 2026-12-10 |
| Q8 | Which invoice fields are legally required (GST invoice) | Legacy GST invoice fields | WP7, WP16 | Abhay will show the invoice; decide then | Open |
| Q9 | Which `.MDB` files are the real data, and what are the `XXDATAS*`, `START`, `OLD DATAS`, `1.MDB` copies | Migrate only the financial-year files in section 6.3 | WP17 | Client does not know. Start with an empty database; the shop types in all data. No migration | Answered 2026-12-10 (client to confirm in writing) |
| Q10 | Year-end: must OPENING and LM1 carry over exactly, and must old years stay readable | Carry over exactly; old years stay readable through the migrated history | WP14, WP17 | | Open |
| Q11 | Due-bill check (`billduecheck.bas`): what does it check, and when is it shown | Show a warning list on the billing screen | WP9 | Warn about bills that are due for payment | Answered 2026-12-10 |
| Q12 | Form `MEDICAL` ("Medical Shop Management"): purpose, and still used? | Not built | WP1 | Not used | Removed 2026-12-10 (client to confirm in writing) |
| Q13 | Leftover forms (Form1, Form3, CASH, Copy of frmreceiptentry, FrmCopy): can they be removed? | Not built | Inventory | | Open |
| Q14 | Report `frmrptpurret` (title "BILLWISE SALES"): which report is it? | Built as billwise sales | WP11 | Client does not know; build as the legacy app does | Answered 2026-12-10 |
| Q15 | Receipt allocation: which bills does a receipt pay first | Oldest bills first | WP9 | Oldest bills first | Answered 2026-12-10 |
| Q16 | Email: which SMTP account, and what is sent | Settings field; send receipt and report PDFs when asked | WP15 | The shop's own Gmail; bills and invoices sent as PDF | Answered 2026-12-10 |
| Q17 | Accounts package: format of the accounts transfer file | CSV with date, account code, debit, credit, narration | WP13 | Client does not know; build as the legacy app does | Answered 2026-12-10 |
| Q18 | Legacy duplicate modules (PublicFunction and publicfunctions, GlobalValues and globalvariables): which behaviour is correct | Use the copy the legacy forms call most | WP2, WP5 | Follow the newer copy | Answered 2026-12-10 |
| Q19 | Does the shop sell to customers outside Kerala (IGST)? | Bills charge CGST and SGST, as the legacy program does | WP7 | | Open |
| Q20 | Is 12% GST still right for any product? | Start with 0%, 5% and 18%; the shop can add 12% | Go-live | | Open |
| Q21 | Cancelling a bill from an earlier day: cancel it, or make a credit note as the old program did (with a password) | Cancel it; any day | WP07-B3, WP08-B3 | | Open |
| Q22 | Is a discount still given on a bill at the time of payment, as the old program allowed | No discount at payment | WP09-B1 | | Open |
| Q23 | Opening balances: on what date are old unpaid bills taken, and do they need a due date | Not decided; needed before balances are built | Opening balances | | Open |

- Removed by decision D21 (2026-12-18, client to confirm in writing): bill format screen (`frmbillformat`, FR-BIL-19).

Any feature the client removes must be recorded here, with the date and the client's written approval.

---

## 12. Change control

- This SRS is a versioned file in `docs/`. Changes go through a PR, like code.
- A change to a requirement needs approval from both developers and, for client-facing rules, from the client.
- The version number and date at the top are updated on each approved change.
