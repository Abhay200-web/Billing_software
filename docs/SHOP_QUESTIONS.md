# Questions for the shop and the accountant

Collected on 2026-12-16. "Now" says what the new software does until we hear otherwise. Write each answer beside its question, with the date. The codes in brackets are for the developers.

## For the shop

### Billing and customers

| # | Question | Now | Answer |
|---|---|---|---|
| 1 | To cancel a bill from an earlier day, the old program asked for a password and made a credit note. Do you want that, or a simple cancel? (Q21) | Any day's bill can be cancelled | |
| 2 | A customer is over the credit limit, or has an old unpaid bill. Should billing stop, or only warn? (Q5) | Warns only | |
| 3 | What should "release" and "hold" do to a customer? (Q4) | Release skips the overdue warning once | |
| 4 | Do you still give a discount on a bill when it is paid? (Q22) | No. The discount report cannot be built without this | |
| 5 | What do you want to be able to change in the bill's layout? The old settings screen did nothing. (FR-BIL-19) | No bill layout settings | |
| 6 | Should the item search show anything by salesman, and if so what? (D20) | Not built. The salesman is chosen on the bill | |
| 7 | Do you sell to customers outside Kerala? (Q19) | Bills charge CGST and SGST only | |
| 8 | Do you sell anything at 12% GST? Do you still need the flood cess? (Q20, Q1) | 12% can be added; cess follows a setting | |

### Receipts and messages

| # | Question | Now | Answer |
|---|---|---|---|
| 9 | Is the sample receipt layout acceptable? Do you want the customer's place on it? | First draft | |
| 10 | Do you type any names or addresses in Malayalam? | Malayalam would print as black boxes on the receipt | |
| 11 | Do you want text messages? If yes, with a GSM modem (which make and model?) or an online service? (D9) | Messages are off. A modem sender is built but not yet tried on a real modem | |
| 12 | Is this wording right: "Received Rs 200.00, receipt 1 dated 16-12-2026. Balance Rs 430.00. Thank you." | As shown | |
| 13 | The old "Online" menu made a file of stock, bills, purchases and returns (`dataexport.txt`) and copied it to the E: drive. Who received it, and do you still send it? If yes, can you give us a sample file? (FR-INT-04) | Not built. The company-wise stock and sales files already exist | |

### Suppliers and expired goods

| # | Question | Now | Answer |
|---|---|---|---|
| 14 | Are supplier purchase rates always before tax? Does any supplier give a discount on the whole invoice? (B12) | Before tax; discounts on each line only | |
| 15 | A supplier debit note: does only the discount reduce what you owe? (B20) | Yes, the discount only | |
| 16 | Do you ever receive a debit note when you owe that supplier nothing? | It cannot be recorded | |
| 17 | Expiry claims: may you claim goods that have not expired yet, or more than you hold in stock? (B25) | Planned: any batch; a warning if more than the stock | |
| 18 | When the company settles a claim, is it enough to mark those lines as adjusted? May a settled claim still be changed or cancelled? (B25) | Planned: mark only; no change or cancel while marked | |

### Starting up

| # | Question | Now | Answer |
|---|---|---|---|
| 19 | From what date should old unpaid bills be entered, and do they need a due date? (Q23) | Opening balances are not built | |
| 20 | How much cash is in hand on the first day? | Set in Settings; 0 until then | |
| 21 | At year end, must the opening figures carry over exactly, and must old years stay readable? (Q10) | Planned: yes to both | |

### Please confirm in writing

| # | Statement | Answer |
|---|---|---|
| 22 | The new software starts empty, and you type in the data. Nothing is copied from the old program. (Q9) | |
| 23 | Old VAT and CST reports are not needed. (D16) | |
| 24 | The "Medical Shop Management" screen is not used. (Q12) | |
| 31 | When expired goods are returned to the company, the stock leaves the shelf at that moment, and is put back if the return is cancelled. The old program did not reduce stock on this screen. (B26) | |
| 32 | The old "Bill format" screen is not needed: bills print on A4 in one fixed layout with your shop details. (D21) | |

## For the accountant

| # | Question | Now | Answer |
|---|---|---|---|
| 25 | Cash and credit bills share one number series, and every series restarts at 1 on 1 April. Is that acceptable? (D19) | As described | |
| 26 | A typed supplier invoice total may differ from the calculated one by up to Rs 1.00. Is that limit right? (B12) | Rs 1.00 | |
| 27 | When goods go back to a supplier, how is the GST on them recovered? | The return value leaves GST out, and tax reports do not subtract returns | |
| 28 | Part of a purchase line with a fixed discount is returned. Is the discount shared by quantity? | Yes | |
| 29 | Which fields must a GST invoice carry by law? (Q8) | The fields on the old bill | |
| 30 | What are the ledger codes for CGST, SGST and IGST paid, and for discounts from suppliers? | The tax codes are blank; supplier debit notes are not posted | |
