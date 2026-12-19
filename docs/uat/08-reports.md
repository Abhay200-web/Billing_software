# 08 Reports

Rules from the SRS (FR-RPT, FR-TAX). Use the three golden bills of script 05 (net Rs 4,883.00, Rs 2,772.00 and Rs 10,238.00 on one day) and the returns of script 06.

| Step | Do this | Expect | Result |
|---|---|---|---|
| 1 | Open the sales register for the day. | Three bills with customer, taxable value, tax and net. The net total is Rs 17,893.00. | |
| 2 | Open the cash and credit sales report. | The cash and credit totals add up to the register total. | |
| 3 | Cancel one bill and open the register again. | The cancelled bill is left out of the total. | |
| 4 | Filter the sales report by salesman, by route, by customer and by company. | Each filter shows only its bills. A "region" is the bill's route. | |
| 5 | Open the sales ledger and billwise sales. | Bills grouped by customer, each with a subtotal. | |
| 6 | Open the "more reports": sold lines grouped by salesman then customer. | Each group has a total and the grand total equals step 1's taxable total. | |
| 7 | Open the "summary reports": bills by salesman, by route, by customer. | Totals match. | |
| 8 | Open the less-margin sales report. | Only products marked low margin are listed. | |
| 9 | Open the sales tax register and taxable sales by tax rate. | CGST and SGST at 2.5% each. The rate totals add up to the register. | |
| 10 | Open taxable purchases and taxwise purchases for a period with a purchase of Rs 600.00 at 5%. | Taxable Rs 600.00, GST Rs 30.00. | |
| 11 | Look at the sales return reports and "sales less returns" for the period. | As in script 06, steps 8 and 9. | |
| 12 | Export the register to Excel and to CSV. | The files open and have the same rows and totals as the screen. | |
| 13 | Print a report. | A4 page with a title, period and totals. | |
| 14 | Write the Viva file for a day with 7 pieces bought, 3 sold, and one piece returned. | Bought 7, sold 2, and the stock at the end of the day matches the stock history. The file is named DDMMYYYY.TXT. | |

**Pending Q:** the discount report is not built (no payment discounts exist, Q22). Tax reports do not subtract returns until Q27 is answered. Credit-note adjusted bills wait for WP08-B3.
