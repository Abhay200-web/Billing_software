# Pharmacy / Surgical Distribution Billing System — Feature Documentation (As-Is)

> **Reference only.** This is a copy of the legacy analysis. Section 9 (suggested stack, C# / .NET) is superseded. The project uses Python 3.11, PySide6, and SQLite. See `SRS.md` and `CLAUDE.md`.

Source scanned: `REDIS\SPSURGICALS-ARANATTUKARA\` (full VB6 project: `Pharmacy.vbp`, 167 `.frm` forms, 12 `.bas` modules, `.frx` resources, Access databases) and the shipped binary `REDIS\Pharmacy.exe` (VB6, 7 MB).
Skipped as requested: the dated backup folders `31032023`, `31032024`, `31032025`, `31-03-2026`.

Verification: the `.exe` matches the source. The About box text ("PHARMACY MANAGEMENT SYSTEM", "Developed By GENISYS COMPUTERS Thrissur"), login caption ("Login INVENTORY") and menu captions all appear in the binary.

Limit: I could not open the `.MDB` files with a table reader. The table and field lists below come from the SQL and field references in the code, plus string scans of the database. An exact schema dump still needs an Access/MDB viewer (see "Open items").

---

## 1. What the system is

A Windows desktop **pharmacy / surgical-goods distributor (stockist) management system**. It covers:
- Purchasing from companies and suppliers
- Batch-wise stock with expiry tracking
- GST invoicing for retail and credit customers, with returns, credit/debit notes and receipts
- Stock and sales reporting
- Route/salesman/area wise operations
- Expiry claims to companies
- Acknowledgment slips for field staff
- Basic accounting transfer and daily/monthly closing

It is a single-branch, multi-user LAN-style app with a login, role-based access, and an activity log.

---

## 2. Current architecture (as-is)

| Layer | What it is |
|---|---|
| Language / UI | Visual Basic 6 (MDI parent form `MDIPharma`, about 150 menu entries) |
| Database | Microsoft Access `.MDB` (Jet 4.0 OLEDB, `Data Source=DATAS.MDB`), one file per financial year plus `1.MDB`, `ACC.MDB`, `OLDDATAS.MDB` |
| Data access | ADO (`ADODB.Recordset`, `Connection`), with `adOpenKeyset` / `adLockOptimistic` cursors |
| Reporting | Data Reports (`DataReport1–4.Dsr`), VB Printer output, text files (`REPORT.TXT`, `2.TXT`), Excel/CSV writes |
| Printing | Laser/A4 (`LazerPrint`, `PRINTLAZERBILL`), dot-matrix/small-printer mode (`PRINTERSMALL` flag) |
| OCX/DLL dependencies | MSCOMCTL, MSCOMCT2, MSCOMM32 (serial/GSM modem SMS), MSWINSCK (Winsock), MSMASK32, MSFLXGRD, MSHFLXGD, MSDATGRD, MSDATLST, RICHTX32, COMDLG32, MSADODC, FM20, MSDERUN, MSBIND, MSDBRPTR, MSSTDFMT |
| Helper executables | `accounts.exe` (accounts companion, with `ACC.MDB`), `DATAEXPORT.exe` (online statement export), `easendmail.exe` + `attrichSendMail.dll` (SMTP email) |
| Batch/scripts | `back.bat` (copy DB to `E:\NEWBACK`), `Rename.bat`, `ADV.BAT` / `REV.BAT` (tear-off printing), `online.BAT`, `COPIES.BAT` |
| Hardware | Serial/GSM modem for SMS (MSComm), printers (laser and dot-matrix) |

**Hardcoded locations found in the code:** `D:\OLDDATAS.MDB`, `D:\TMPDATAS.MDB`, `1.mdb`, `Z:\DALMA\Datas.mdb`, `E:\NEWBACK\`, `E:\OrderPro\Dropbox\OrderPro\Update\` (PendingBills.CSV, CustomerDatas.CSV), `D:\MAIL\ESALES.XLS`, `D:\PROGRAM FILES\WINZIP\winzip32.exe`.

---

## 3. Feature catalogue (by module)

### 3.1 Security, users and system
1. **Login** with username and password. Passwords use a custom shift cipher (see section 7, item 1). Failed logins are logged.
2. **Administrator vs restricted user**. Administrators see everything. Restricted users get per-form access from the `USERACCESS` table (`Assignaccess`).
3. **User management**: create/edit users, flags for administrator and access rights (`frmnewuser`, `frmOnewuser`, `Usermaster`).
4. **Activity log**: `LogEvent` writes `LOGMASTER` (user, form, action, time). It is called from about 25 forms on key actions (login, failed login, saving bills, purchases, receipts, and similar). Viewable through "View Activity Log". It is not every click.
5. **Log off**, **Exit**, **About**, **Help** (customer help form).
6. **System settings** (`CONFIG` / `PARAMETERMASTER`): shop name, address (3 lines), shop GSTIN, two phone numbers, two drug licence numbers, printer mode, and running counters for bills, credit notes, debit notes, receipts, claims, payments, excess/short entries, supplier debit notes, and returns.
7. **Find / Find Next / Copy / Paste** (standard edit menu).
8. **Compact Database**: present in the menu but shows "Feature Not Available".
9. **Backup**: WinZip-based copy of `DATAS.MDB` to a hardcoded WinZip path.
10. **Daily Sales Closing** (`FrmSalesClosing`): shows the current bill date and a "change to system date" option, closes the day's sales, and copies the DB to `E:\NEWBACK\` via `back.bat`.
11. **Monthly Closing** (see 3.9).
12. **Tab Options**: "Create Tab Data" exports pending credit bills (over Rs 5 outstanding) and customers to CSV for the handheld/salesman order app ("OrderPro"). "Remove Pending Orders" clears pending order rows.

### 3.2 Master data
| Master | Purpose / key fields seen in code |
|---|---|
| **Product** (`PRODUCTMASTER`) | Code, name, company code, division/category, content (generic) code, pack size, strip size, HSN code, rack number, MRP, PRATE (purchase rate), SRATE (sales rate), PTR, stock (total TSTOCK), opening, LM1/LM2 (last-month stock), sales, free stock, tax codes, reorder level, lock flags for MRP/PTR/PRATE/discount, helpstring |
| **Company** (`COMPANYMASTER`) | Manufacturer/principal name, address, phones, sold-to info, grouping; company owner code |
| **Division** (`DIVISIONMASTER`) | Division per company, sales-tax split |
| **Category** (`CATEGORYMASTER`) | Product category |
| **Content / generic** (`CONTENTMASTER`) | Generic/salt name linked to products |
| **Customer** (`CUSTOMERMASTER`) | Code, name, address, place, area code, route code, salesman, phone, email, GSTIN, KGSTIN, CSTIN, credit limit (CLIMIT), doctor link, balances, release flag |
| **Supplier** (`SUPPLIERMASTER`) | Code, name, address, GSTIN, phones |
| **Salesman** (`SALESMANMASTER`) | Code, name, region/area |
| **Route / area** (`ROUTEMASTER`) | Route code and name; "Route Change" and "Customer Change" move customers between routes |
| **Tax** (`TAXMASTER`) | Code and percent for GST (CGST/SGST/IGST), CST, and legacy VAT 5% and 14% slabs (`VAT5`, `VAT14`, `TXBLE5`, `TXBLE14`) |
| **Doctor** (`DOCTORMASTER`) | Doctor name/code (a hospital field also appears in the data; use to confirm) |
| **Store** (`STOREMASTER`) | Store/godown master |
| **Bank** (`BANKMASTER` / "Add New Bank") | Bank names for cheques and DDs |
| **Account** (`ACCMASTER`) | Ledger codes for accounts transfer |
| **Free offer** (`FREE` / `FREETEMP`) | Product-based free-quantity offers with dates and company |

Each master has an "Add/Edit" form with Save, Delete, Help and Cancel. Each also has a sorted printed list.

### 3.3 Purchase
- **Purchase entry** (`PURCHASEMASTER` / `PURCHASEDETAILS`): supplier, supplier invoice no and date, product, batch, expiry, MRP, PTR/PRATE, quantity, free quantity, discount %, tax, and totals. Updates batch stock and product totals.
- **Edit purchase** (both master-level and item-level forms).
- **Purchase cancel** (with stock reversal).
- **Purchase return** (goods returned to supplier) and **Purchase return cancel**.
- **Purchase order** (`PURCHASEORDERMASTER` / `PURCHASEORDERDETAILS`): order to companies, with print.
- **Purchase payment / Payment entry** (`PAYMENTENTRYMASTER`): payments to suppliers, with cheque details.
- **Supplier debit note** (`SUPPDBNOTE`): debit notes issued to suppliers.
- **Supplier outstanding** and **supplier-wise purchase report**.
- **Batch split** (split one batch into two) and **batch edit** (change batch details, expiry, rate; locked batches).

### 3.4 Sales and billing
- **Billing** (`FRMBILLING`): the core screen.
  - Item search by code or name (item help popup) and by company, supplier, or salesman
  - **Automatic batch allocation** (FIFO by entry date, skipping locked batches and expired stock)
  - Batch expiry: a warning when stock expires within 90 days ("Short expiry continue?")
  - Price fields: MRP, rate, selling rate (SRATE), CST added to rate for the batch
  - Item discount %, bill discount amount, bill discount %
  - Free quantity from offers (`FREEQTY`)
  - **Cash and credit** modes (separate bill number series when `CACRSEPERATE` is set)
  - Customer selection, salesman, "supplied by" person, route, delivery date
  - **Customer GSTIN check**: if a customer has no 15-character GSTIN, the bill is flagged with the `KFC` cess flag (see 9)
  - Credit-note and debit-note adjustment on the bill (`CREDITNOTE`, `DEBITNOTE`)
  - Bank charges, cash received, net amount, rounding (`COINROUND`)
  - Retail vs wholesale rate mode (`ChkRetail` uses `RETAILRATE`; `SameRate` uses the entered rate)
  - "Neethi" flag and "exoffer" (offer applied) flag
  - Pending bills view, "view all" view, "select bill" view, previous bills view
  - Edit a saved bill (kept in `EDITBILLMASTER` / `EDITBILLDETAILS` as an audit copy)
- **Printing / copies**: sales bill (GST invoice and simple bill), bill copy, invoice copy, credit-note copy, debit-note copy, excess copy, short copy, claim copy, order copy, receipt copy, purchase invoice copy. Amounts are printed in words (`RUPEESINWORDS`).
- **Bill format designer** (`frmbillformat` / `BILLFORMAT`): column layout per printed bill.
- **Cancel bill** (`frmbillcancel`): marks the bill cancelled and reverses stock.
- **Bill search / receipt search** (`FrmBillSearch`).
- **Dummy billing** (`DummyBill.bas`): a practice/training bill that does not change stock.
- **Customer change** on a saved bill (`FrmCustomerChange`).
- **Sales return** (`frmsalesreturn`): returns from customers, stock back in, linked to the original bill.
- **Damage/expiry/breakage return** (`FrmsalesreturnD`): returns for damaged, expired, or broken goods.
- **Credit notes** (`Frmcreditnote`): created on return or as an adjustment. Includes:
  - settlement against bills (`frmcreditsettle`, `frmcreditsettleR`)
  - cancel and copy
  - edit credit note (`FrmEditCreditnote`)
  - adjustment to bills (`frmcrnadj`)
  - "credit-note adjusted bills" report
- **Debit notes** (`frmdebitnote`): settlement, cancel, copy.
- **Excess entry** and **shortage entry** (`frmexcess`, `frmshort`): record stock found above or below book, with copies.
- **Damage entry** (`frmdmgentry`).
- **Expiry claims to companies**: claim entry (`FrmClaim`), claim copy, claim adjustment (`FrmClaimAdj`), claim cancel. Claim numbers come from the `CLAIMNO` counter.
- **Expiry return to company** (`FrmRetToCompany`): returns expired goods to the company, with cancel (`FrmGReturnCancel`) and a report.
- **Order entry** (`frmcompanywiseorder`): customer orders grouped by company. Includes order copy, order cancel, and "Remove pending orders".
- **Acknowledgment system** (for field staff and delivery slips):
  - Acknowledgment issue (`FrmAckIssue`, `ACKISSUE`)
  - Acknowledgment collection/return (`frmackreturn`, `ACKCOLLRETURN`)
  - Returned acknowledgment slips (`FrmBillNos`, `RETURNACK`)
  - Acknowledgment issue report
- **E-Return** (`FrmEReturn`): generates a date-range sales extract to `D:\MAIL\ESALES.XLS` (an Excel file for e-filing or company submission; the exact recipient is to be confirmed).
- **Viva / Transfer** (`FrmViva`): for a chosen date, resets product `T1`/`T2` counters and reads sales and returns for transfer. Purpose to be confirmed.
- **Tear-off print** (`MnuTear_Click`): runs `ADV.BAT`, prompts the user to tear the printed bill, then runs `REV.BAT`.
- **Send SMS** on receipt (`FrmSmsSend`, `frmsms`): sends SMS through an attached GSM modem over serial (MSComm). Send receipt SMS to customers.
- **Item search** (`FrmSearchItem`) and **find** (`frm_Find`).

### 3.5 Receipts and collections
- **Receipt entry** (`frmreceiptentry`, `RECEIPTENTRYMASTER` / `RECEIPTENTRYDETAILS`): receive payment from a customer. Modes include cash, cheque, and DD (demand draft). Cheque details are recorded (number, date, bank code/name). Receipt details link to the bills being paid (the join is `RECEIPTENTRYDETAILS` with `BILLMASTER`).
- **Bank charges** on receipt.
- **Receipt cancel** and **receipt copy**.
- **Modewise receipt** (`FrmModewiseReceipt`): receipt totals split by payment mode.
- **Cheque cleared date** (update when cheques clear).
- **Not-deposited cheques report** (`FrmRptnotdeposited`).
- **Receipt ledger** and **payment entry report** (`FrmRptPayment`).
- **Debit / credit settlement** against bills (see 3.4).

### 3.6 Customer receivables and outstanding
- **Outstanding list** (`frmoutstanding`): customers with balances.
- **Agewise outstanding** (`frmAgewiseOutstanding`): aged buckets (fields for 35, 60, 90, and 90+ days).
- **Customer ledger** (`FrmRptCustomerLedger`): all bills, receipts, and credit/debit notes for one customer.
- **Release customers** (`FrmRptRelease`, `FrmRptRelease.frm`, `RELEASE` table): lists customers released for credit or hold; the exact meaning is to be confirmed.
- **Billwise sales** and **customer-wise sales** summary (see section 4).

### 3.7 Stock and inventory
- **Stock register**, **stock ledger**, **stock & sales register / summary**, **stock & sales status**, **closing register**, **stock valuation** (`frmrptstval`, division totals).
- **Batch report** (`FRMRPTBATCH`) and **productwise batchwise** (`frmrptprodbatch`).
- **Zero stock report** and **zero stock reset** (`Form2`, "Zero Stock").
- **Non-moving and short-expiry items** (`frmrptnonmoving`, `frmrptshortexpiry`, `frmrptexpiry`).
- **Short-expiry items list** and **short items list**.
- **Stock verification** (`frmStockVerification`): physical count vs system (`TSTOCK` vs `STOCK`). Can use previous year's data file.
- **Stock error check** (menu item, "Stock Error Check"): purpose inferred to be a product-vs-batch consistency check; to confirm.
- **Reorder stock** (`ReOrderStock`): lists items under reorder level.
- **Product transfer** (`frmProductTransfer`): moves products between product codes or companies, logged to `PRODUCTTRANSFERLOG`. "Check transfer details" (`FrmTransferCheck`) verifies this.
- **Companywise stock and sales upload** (`FrmCompnaywiseAnalisysupload`): exports stock and sales for each company to an upload folder (an `FTPFOLDER` field exists in the code for FTP).
- **Areawise sales upload** (`FrmAreawiseupload`): exports sales by area.
- **Online statement generation** (`MnuOnline_Click`): runs `DATAEXPORT.exe` and copies the result to `E:\`.

### 3.8 Accounts and tax
- **Accounts transfer** (`FRMACTR`): posts the period's sales, purchases, receipts, and returns to `ACC.MDB` / `accounts.exe` as ledger entries. Uses `ACCMASTER`, `AUTO_NUM`, and `transactiondetails`.
- **Check account transfer** (`FrmTransferCheck`).
- **Temporary daybook** (`FrmTmpDaybook`).
- **Bank reconciliation** (`FRMBRS`): form exists; exact behaviour to confirm.
- **Tax reports**: sales register (sales tax), taxable purchases, taxwise purchases, taxable sales (`frmrpttaxable`), and VAT 5% / 14% split for old periods.
- **GST**: per-product CGST/SGST (and IGST field) and optional CST. Invoices show tax-wise breakup.
- **Discount report** (`FrmRptDiscount`, "Discount Details"): discount figures per period.

### 3.9 Closing and period control
- **Daily sales closing** (see 3.1).
- **Monthly closing** (`mnumonthclose_Click`): shifts last-month stock (`LM2 = LM1`, `LM1 = OPENING`, `OPENING = STOCK`), copies sales to `LMSALE`, and stamps the close date in `CONFIG.CLDATE`.
- **Year-end**: the app uses one `.MDB` per financial year (`31032023`, `31032024`, `31032025`, `31-03-2026` backups, and `20242025 DATAS.MDB`). Opening stock carries over through `OPENING`.

### 3.10 Reports (complete list from the menu)
**Sales:** XXX-wise sales and XXX-wise summary (company/customer/area template); cash and credit sales; sales register (sales tax); sales ledger; billwise sales; less-margin product sales; regionwise/salesman sales; companywise average sales; companywise sales; customerwise sales; customerwise sales summary; credit-note adjusted bills; customerwise productwise sales; Companywise customerwise sales (Excel export).

**Stock:** closing register; stock & sales register; stock ledger; stock valuation; stock & sales summary; productwise batchwise; batch report.

**Purchase:** purchase register; purchase ledger; invoice-wise purchase; payment entry details; purchase outstanding; taxwise purchase; purchase/sales/stock report.

**Sales return:** sales return register (datewise); return ledger (billwise, with details, companywise, with party); return to company.

**Others:** non-moving and short-expiry items; receipt ledger; modewise receipt; outstanding; agewise outstanding; acknowledgment issue report; acknowledgment returns; offer-granted (free) items; free comparison; free ledger; excess ledger; short ledger; purchase return ledger; release customer details; discount report (receipt); salesmanwise item sales; zero stock; not-deposited cheques; customer ledger; daily sales ledger.

**Output formats:** printed (laser/A4 and dot-matrix), screen preview (`&View`), text files (`REPORT.TXT`, `2.TXT`, `D:\2.txt`), CSV (`PendingBills.CSV`, `CustomerDatas.CSV`), Excel (`ESALES.XLS`, Companywise customer Excel).

### 3.11 Other utilities
- **Item search** and **bill search** windows.
- **Tear-off print** (see 3.4).
- **Email**: menu item exists (`MnuSendEmail_Click`) but has no code, so the feature is not implemented. The email components (`easendmail.exe`, `attrichSendMail.dll`) are shipped but not wired up.
- **Help and About** windows.

---

## 4. Key business rules (taken from code)

1. **Batch allocation (billing)**: for each item, select batches with stock > 0, not locked, not expired (or with no expiry), ordered by entry date (oldest first). Stock reduces from the batch row that was selected.
2. **Short-expiry warning**: if any batch has an expiry date within 90 days of today, ask "Short expiry continue?". Default answer is No.
3. **Line calculation**:
   - Taxable = quantity × rate
   - minus item discount % (rounded to 2 dp)
   - minus line discount % (rounded to 2 dp)
   - Tax = taxable × (CGST% + SGST%) / 100 (rounded to 2 dp)
4. **Bill totals**:
   - Total = sum of taxable values
   - Amount = taxable + tax
   - Net = amount − bill discount (TXTDISCOUNT)
5. **Stock on sale**: quantity + free quantity is deducted from batch stock, and the product total is updated (`TSTOCK`).
6. **Cash vs credit**: cash bills are settled at billing (`SETTLED = Y`, `AMOUNTR = net`). Credit bills stay open against the customer until receipts are allocated.
7. **Numbering**: bill, credit note, debit note, receipt, claim, payment, excess, short, supplier debit note, and return numbers come from counter tables (`AUTOBILLNO`, `AUTOCRNO`, `RECPAUTO`, `CONFIG` counters).
8. **Edit audit**: before editing a bill, its rows are copied to `EDITBILLMASTER` / `EDITBILLDETAILS`.
9. **Customer GSTIN**: a customer with no GSTIN, or a GSTIN that is not 15 characters, gets the `KFC` flag on the bill (`CESSEXIST` must be on for this check to run).
10. **Monthly rollover**: LM2 ← LM1, LM1 ← OPENING, OPENING ← STOCK, LMSALE ← SALES.
11. **Credit limit / release**: customers have a credit limit (`CLIMIT`) and a release table. The exact enforcement logic is to be confirmed.

---

## 5. Data model (tables seen in code)

Core transaction tables:
- `BILLMASTER` / `BILLDETAILS`: sales invoices (bill no, date, customer, cash flag, discount, credit/debit adjustment, net amount, amount received, cancelled flag, user, time, form type)
- `SRETBILLMASTER` / `SRETBILLDETAILS`: sales returns
- `PURCHASEMASTER` / `PURCHASEDETAILS`: purchase entries
- `PURCHASERETURNMASTER` / `PURCHASERETURNDETAILS`: purchase returns
- `PURCHASEORDERMASTER` / `PURCHASEORDERDETAILS`: purchase orders
- `ORDERDETAILS`: customer orders
- `RECEIPTENTRYMASTER` / `RECEIPTENTRYDETAILS`: receipts, cheque details, bank charges
- `DEBITNOTEMASTER` / `DEBITNOTEDETAILS`, `SUPPDBNOTE`: debit notes
- `BCREDITSETTLEMENT`, `RCREDITSETTLEMENT`, `BDEBITSETTLEMENT`, `RDEBITSETTLEMENT`: settlements
- `EXCESSDETAILS`, `SHORTDETAILS`, `DAMAGEMASTER`: stock adjustments
- `CLAIMMASTER` / `CLAIMDETAILS`: expiry claims
- `FREE` / `FREETEMP`: free-offer schemes
- `ACKISSUE`, `ACKCOLLRETURN`, `RETURNACK`: acknowledgment slips
- `PAYMENTENTRYMASTER`: supplier payments
- `TRANSACTIONDETAILS`, `ACCMASTER`, `AUTO_NUM`: accounts transfer
- `EDITBILLMASTER` / `EDITBILLDETAILS`: edit audit

Stock and batch:
- `BATCHDETAILS` (and `BATCHDETAILS1`, `BATCHDETAILS2`): batch-wise stock (batch no, item code, expiry, MRP, PRATE, SRATE, PTR, stock, qty, free, locked flag, entry date, CST/GST code, slno as primary key)
- `PRODUCTMASTER`: product totals and monthly stock fields
- `OLDBATCH`, `TBATCHDETAILS`, `STOCKTEMP`, `NEWSTOCKTEMP`, `PRODUCTTRANSFERLOG`

Masters: `PRODUCTMASTER`, `COMPANYMASTER`, `DIVISIONMASTER`, `CATEGORYMASTER`, `CONTENTMASTER`, `CUSTOMERMASTER`, `SUPPLIERMASTER`, `SALESMANMASTER`, `ROUTEMASTER`, `NEWROUTEMASTER`, `TAXMASTER`, `DOCTORMASTER`, `STOREMASTER`, `USERMASTER`, `USERACCESS`, `PARAMETERMASTER`, `CONFIG`, `BILLFORMAT`, `BILLFORMATV`.

Control and logs: `LOGMASTER`, `AUTOCRNO`, `AUTOBILLNO`, `AUTO_NUM`, `RECPAUTO`, `RELEASE`, `REGISTRY`, `ZALLOTING`, `ZALLOTED`, `ZBATCH`, `OUTSTANDING`.

Many field names in the code are short or cryptic (`PNO`, `ENO`, `RNO`, `SRET`, `LM1`, `LM2`, `T1`, `T2`, `COLCSTCODE`, `ZSTOCK`). Each needs its own schema entry during the rebuild.

---

## 6. Integrations and external dependencies
- **SMS**: GSM modem over a serial COM port (MSComm)
- **Email**: components shipped (`easendmail.exe`, `attrichSendMail.dll`) but the email menu is not implemented
- **Accounting**: `accounts.exe` + `ACC.MDB`
- **Online export / statement**: `DATAEXPORT.exe`, copied to `E:\`
- **Field app**: "OrderPro" (handheld/salesman order taking), exchanged via CSV files in a Dropbox-synced folder
- **Backup**: WinZip (`winzip32.exe`) at a hardcoded path, plus DB copies to `E:\NEWBACK\`
- **FTP**: an `FTPFOLDER` setting exists for uploads
- **Printers**: laser (A4) and dot-matrix/small printer modes; tear-off printing via batch files

---

## 7. Known problems and risks (for the rebuild)
1. **Weak password storage**: a reversible per-character shift cipher (`Encryptpassword`: char − i²; `decryptpassword`: char + i², after uppercasing). Passwords are case-insensitive and can be recovered by anyone who has the code.
2. **Hardcoded paths**: many drive letters and folders (`D:`, `E:`, `Z:\DALMA`, `E:\OrderPro\...`, WinZip path). The app breaks on any other PC.
3. **Single Access file per year**: no real concurrency control, and corruption risk with multiple users and crashes. Year-end files are manual copies.
4. **Compact/repair disabled**, email handler empty, and several menu items are placeholders.
5. **Code bloat and dead copies**: 167 `.frm` files include copies such as `Form1`, `Form2`, `Form3`, `CASH.frm`, `Copy of frmreceiptentry.frm`, `oFrmEditPurchaseItems.frm`, plus `.LOG` and `.TMP` debris.
6. **SQL built by string concatenation** from text boxes. A quote in a name or a bad value can break queries or be used for injection (low risk on a local file DB, high risk if moved to a server).
7. **Money stored as Double and rounded per step**. Totals can differ by a paisa depending on the order of operations.
8. **Tax regime mixed**: GST, CST, and legacy VAT 5%/14% fields all live in the same schema.
9. **Business rules spread across forms**: calculation, batch selection, and stock updates are repeated inside each form instead of one service layer, so changes must be made in many places.
10. **Hardcoded business constants**: 90-day expiry window, Rs 5 outstanding threshold for tab data, and cell/field positions.

---

## 8. Open items to confirm with you (I could not confirm these from code alone)
1. **KFC flag**: what it stands for and when the cess applies (likely Kerala Flood Cess, to confirm). The flag is set when a customer has no 15-character GSTIN (see section 4, item 9).
2. **Viva/Transfer**: exactly what gets transferred and to whom.
3. **E-Return**: who receives `ESALES.XLS`, and what the e-return format is.
4. **Release customers**: the business rule for release/hold.
5. **Credit-limit enforcement**: whether billing blocks customers over `CLIMIT`.
6. **Tab data / OrderPro**: is that handheld app part of what you want to rebuild or keep as-is?
7. **Multi-user needs**: how many PCs use the DB at the same time.
8. **Print formats**: which invoice layouts are legally required (GST invoice fields).
9. **Schema**: a full table and column dump from the `.MDB` files (with an MDB viewer) to confirm the field list in section 5.
10. **Year-end process**: whether `OPENING` and `LM1` must carry over exactly, and whether old years need to stay readable.

---

## 9. Suggested stack to rebuild (end to end)

**Recommended (Windows shop, offline-first, printing and serial SMS needed):**
- **Language / framework**: C# on **.NET 8**, desktop UI with **WPF** (or WinForms if your team is faster in it)
- **Database**: **SQL Server Express** for multi-counter LAN, or **SQLite** if the shop is a single PC. Use EF Core (or Dapper for speed on reports)
- **Business logic**: a separate service layer (billing, batch allocation, GST, stock posting, closing). Unit-test the billing math before the UI
- **Reports and invoices**: **QuestPDF** (A4 invoices, reports, PDF output); ESC/POS for thermal or dot-matrix printers
- **Excel / CSV**: **ClosedXML** (replaces the current raw-file Excel writes)
- **Email**: **MailKit** (replaces the unused EASendMail)
- **SMS**: GSM modem via `System.IO.Ports` (same as now), or an SMS HTTP API (MSG91, Twilio, or similar) if you prefer no modem
- **Backup**: built-in scheduled DB backup to a configurable folder (no WinZip dependency)
- **Auto-update**: **Velopack** or Squirrel
- **Logging**: **Serilog** to file (replaces the LOGMASTER table for system errors; keep LOGMASTER for user actions)
- **Migration**: a one-off tool that reads the old `.MDB` files through the Access OLEDB (ACE) provider and maps them into the new schema, including opening stock and open receivables

**If you later need multi-branch, web, or mobile access:** ASP.NET Core Web API + PostgreSQL + a React or Blazor front end, with the same service logic. Keep the WPF client as the counter app and add the web/mobile layer on top, instead of starting with a web-only system.

**Why not stay on VB6/Access:** VB6 is out of support, Jet 4.0 is 32-bit and fragile for multi-user, and the code has hardcoded paths and a weak password scheme.

---

## 10. What to send next
When you are ready, tell me the new features you want. I will map each one to the existing modules and show which tables, forms, and rules it touches, so the rebuild plan starts from this list.
