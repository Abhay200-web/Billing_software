# 09 Accounts and exports

Rules from the SRS (FR-ACC, FR-INT, FR-STK-10). The accounting package that reads the transfer file is run by the shop's accountant.

| Step | Do this | Expect | Result |
|---|---|---|---|
| 1 | Set the ledger codes in Settings, including the CGST, SGST and IGST paid accounts. | Saved. Blank tax codes are refused or flagged when you transfer. **Pending shop/accountant list 30** (the real codes). | |
| 2 | Run the accounts transfer up to a date with bills, receipts, a purchase and a cash day. | A CSV file with date, account code, debit, credit and narration. Two rows for every entry. | |
| 3 | Add up the debit and credit columns. | They are equal. | |
| 4 | Run the transfer again for the same period. | Nothing is posted twice. | |
| 5 | Cancel a bill after it was transferred, then run the transfer check. | The check lists the day and marks it as different. | |
| 6 | Open the day book for a day. | Opening cash (the Settings amount plus earlier days), cash sales as one total, cash receipts, cash paid to suppliers, and the closing cash. | |
| 7 | Reconcile bank cheques for a date range (script 07, step 5). | Cleared dates are saved. | |
| 8 | Write the stock upload and the sales upload for one company. | Excel or CSV files in the export folder with the right columns. The quantities agree with the stock history. | |
| 9 | Write the company-wise customer-wise file. | One row per customer and product, with the supplier invoices. | |
| 10 | Write the OrderPro files. | `PendingBills.CSV`, `CustomerDatas.CSV` and `ProductDatas.CSV` in the OrderPro folder, in the old layout. | |
| 11 | Send an email with a report or receipt PDF to a test address. | It arrives with the PDF attached. | |

**Pending Q:** Q3 (the E-Return file is not built), shop list 13 (the old "Online statement" file is not built until the shop says who needs it).
