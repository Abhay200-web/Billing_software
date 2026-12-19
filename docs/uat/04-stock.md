# 04 Stock

Rules from the SRS (FR-STK) and the golden stock cases (`docs/STOCK_GOLDEN_CASES.md`).

| Step | Do this | Expect | Result |
|---|---|---|---|
| 1 | Buy a product in three batches with different expiry dates, 10 pieces each (first expiring soonest). | Product stock is 30. Each batch shows 10. | |
| 2 | Sell 15 pieces on one bill. | The soonest-expiring batch goes to 0 and the next batch goes to 5. The bill shows both batches. Locked and expired batches are skipped. | |
| 3 | Sell with a batch chosen by hand. | The chosen batch is used and the others are not touched. | |
| 4 | Try to sell more than is in stock. | Refused with a plain message. Nothing is saved. | |
| 5 | Open the stock history of the product. | Every purchase, sale and change is listed in date order. The running stock matches the product's stock. | |
| 6 | Count the stock: enter a count 2 pieces below the system for one batch. | The stock is corrected at once with the reason "Stock verification". The difference is listed. | |
| 7 | Open a count list, let someone else sell one piece, then save the count. | Refused: the stock changed after the list was opened. | |
| 8 | Transfer a product to another company. | The product gets a new code. Its stock and old bills follow it, and the transfer is logged. | |
| 9 | Split or edit a batch (price, expiry) and look at old bills. | Old bills keep their own saved batch and price. | |
| 10 | Worked check (golden product): receive 5, 2, 2, 2 and 12 in five batches and sell 5, 2, 2, 2 and 6. | 23 received, 17 sold, closing stock 6, all in the last batch. | |
