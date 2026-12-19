# 03 Purchases

Rules from the SRS (FR-PUR) and HANDOFF B12. Use one product with a 5% GST tax code and one supplier. Money is in rupees and paise.

| Step | Do this | Expect | Result |
|---|---|---|---|
| 1 | Enter a purchase from the supplier: 10 pieces, rate Rs 60.00, no discount, a batch number and an expiry date two years away. The supplier invoice total typed is Rs 630.00. | Taxable Rs 600.00, GST Rs 30.00, total Rs 630.00. The batch is created with 10 in stock and the product's stock goes up by 10. | |
| 2 | Enter the same supplier invoice number again, in the same year. | Refused: that supplier invoice was already entered. | |
| 3 | Enter a purchase where the typed supplier total is Rs 105.00 different from the calculated total. | Refused: only up to Rs 1.00 of difference is allowed. **Pending Q26** (is Rs 1.00 right). | |
| 4 | Enter a purchase with 7 paid and 1 free piece, and a fixed discount of Rs 5. | The free piece adds stock but no value or tax. The discount is taken off. | |
| 5 | Enter a purchase with a batch that has already expired. | You are asked to confirm. Nothing is saved until you do. | |
| 6 | Edit the first purchase: change the quantity to 8. | The stock changes by exactly the difference. The purchase number does not change. | |
| 7 | Cancel a purchase that has no returns. | Stock goes back. The purchase stays listed as cancelled and is left out of totals. | |
| 8 | Return 2 pieces of a purchase to the supplier. | The return is numbered from its own series. Stock goes down by 2. The return value is the product value less the discount share, without GST. **Pending Q27** (how GST is recovered). | |
| 9 | Try to return more than was bought, or more than is now in stock. | Refused with a plain message. | |
| 10 | Try to cancel or edit a purchase that has an active return. | Refused. | |
| 11 | Record a payment to the supplier, part of what is owed. | The balance owed to the supplier goes down by that amount. The payment is listed in the payments report. | |
| 12 | Record a supplier debit note of Rs 1,000 with Rs 100 discount, and set it against an unpaid purchase. | Only the Rs 100 discount reduces what you owe. **Pending shop list 15** (does only the discount count). | |
| 13 | Try a debit note dated before the purchase it is set against. | Refused. | |
| 14 | Look at the activity log. | Each save, edit, cancel, return, payment and note is listed with the user. | |
