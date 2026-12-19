# 05 Billing

Rules from the SRS (FR-BIL, BR-03, BR-04) and decisions D17 and D19. Sample products: tax code 5% (2.5% CGST + 2.5% SGST). The three bills below are the first three of the golden test bills (made-up customers).

| Step | Do this | Expect | Result |
|---|---|---|---|
| 1 | Save a credit bill: 30 pieces at rate Rs 155.00. | Taxable Rs 4,650.00. CGST Rs 116.25, SGST Rs 116.25. Amount Rs 4,882.50. Net Rs 4,883.00 with rounding Rs 0.50 shown on its own. | |
| 2 | Save a credit bill: 24 pieces at rate Rs 110.00. | Taxable Rs 2,640.00. CGST Rs 66.00, SGST Rs 66.00. Net Rs 2,772.00, rounding Rs 0.00. | |
| 3 | Save a credit bill: 15 pieces at rate Rs 650.00. | Taxable Rs 9,750.00. CGST Rs 243.75, SGST Rs 243.75. Amount Rs 10,237.50. Net Rs 10,238.00, rounding Rs 0.50 (a half rupee goes up). | |
| 4 | Look at the three bill numbers. | They follow one another (cash and credit share one series). The series starts again at 1 on 1 April. **Pending Q25** (accountant: is that acceptable). | |
| 5 | Save a cash bill with 10 pieces at Rs 100.00 and 2 free pieces. | Net Rs 1,050.00. The free pieces take stock but have no value or tax. | |
| 6 | Add a bill discount of Rs 50.00 to a bill. | The net is lower by Rs 50.00 before rounding. The discount is shown on the bill. | |
| 7 | Sell a batch that has expired. | You are asked to confirm. Nothing is saved until you do. | |
| 8 | Bill a customer who has a credit bill unpaid for more than their credit days. | A warning appears. The bill can still be saved. | |
| 9 | Release the customer once, then bill again. | No warning for that one bill. The release is logged. | |
| 10 | Edit a saved bill: change the quantity. | The stock changes by the difference. The old version of the bill is kept as an audit copy. The bill number does not change. | |
| 11 | Cancel a bill. | The stock goes back. The bill stays listed as cancelled, and its number is not used again. Cancelled bills are left out of every report total. **Pending Q21** (cancel an earlier day's bill). | |
| 12 | Try to edit or cancel a bill that has an active sales return. | Refused. | |
| 13 | Search for a bill by number, by customer, and by date. | The right bills are found. | |
| 14 | Search for an item by part of its name, then by company and supplier. | The item and its batches are listed with stock and the supplier. | |
| 15 | Print a saved bill. | One A4 page: shop details from Settings, customer, lines with batch and expiry, tax per rate, rounding, net amount and the amount in words, for example "Rupees One Thousand Fifty Only". | |
| 16 | Print a training (dummy) bill. | It is marked **NOT A BILL**, has no bill number, and does not change stock. | |

**Pending Q:** Q19 (customers outside Kerala: bills charge CGST and SGST only), Q8 (fields a GST invoice must carry).
