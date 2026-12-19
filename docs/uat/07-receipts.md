# 07 Receipts and money owed

Rules from the SRS (FR-REC, FR-PDF). Start with one customer who has two credit bills: the older for Rs 105.00 and the newer for Rs 210.00.

| Step | Do this | Expect | Result |
|---|---|---|---|
| 1 | Save a cash receipt of Rs 125.50 for the customer. | It pays the older bill Rs 105.00 first and the newer bill Rs 20.50. **Pending Q15** (oldest bills first). | |
| 2 | Try a receipt of more than the customer owes. | Refused: a receipt is never more than the amount owed. | |
| 3 | Save a cheque receipt with a cheque number, cheque date and bank. | It counts as paid when entered. It appears in the waiting cheques list. | |
| 4 | Mark the cheque as cleared on a date. | It leaves the waiting list. Clear the date again and it comes back. | |
| 5 | Mark several cheques cleared on the bank reconciliation screen, with one bad row. | Nothing is saved: all rows are saved together or none. | |
| 6 | Cancel a receipt. | The bills it paid are owed again. The receipt stays listed as cancelled and is left out of every total. | |
| 7 | Open the outstanding report. | Each customer's balance is split by bill age: up to 35 days, 36 to 60, 61 to 90 and over 90. | |
| 8 | Open the customer ledger. | The bills and receipts are in date order and the running balance matches step 7. Credit and debit notes and opening balances are not in it yet. **Pending WP08-B3 and Q23.** | |
| 9 | Show the receipt register for a date range with cash, cheque and DD totals. | The totals by mode match the receipts saved. | |
| 10 | Open a customer with a bill overdue past their credit days in the release list. | They are listed. An administrator can release them, or withdraw the release. | |
| 11 | Download the PDF of a receipt. | An A4 page with shop name, address, GSTIN, licences, receipt number and date, customer, mode (with cheque details), bills settled with amounts, total, the amount in words, printed-by and time, and a footer. | |
| 12 | Compare each total in the PDF with the receipt on screen. | They match to the paisa. | |
| 13 | Download the PDF of a cancelled receipt. | It is marked CANCELLED on every page and keeps the original amounts. | |
| 14 | Turn on receipt text messages, save a receipt, then cancel it before sending. | The message is waiting, then removed. A customer with no usable mobile number gets no message and the receipt still saves. **Pending shop list 11 and 12** (messages wanted, wording). | |

**Pending Q:** Q22 (discount at the time of payment): none is given until the shop says otherwise.
