# WP05-T1: worked stock expectations

Sources: unchanged `tests/golden/stock_batches.csv` and `stock_sales.csv`.
Automated checks: `tests/core/stock/test_golden_stock.py`.

## Historical replays

Receive each batch on its entry date, before sales dated that day. Replay sales
in date and sale-number order. Do not make future receipts available early.
Receive any remaining batches after the last sale. Each of the 24 sale lines
must allocate from its recorded batch reference with the recorded paid/free
quantities. Check history and stock consistency after every sale.

The independently added quantities are:

| Product | Received | Sold | Closing stock | Closing quantities by fixture batch reference |
|---|---:|---:|---:|---|
| 2180003 | 5 + 2 + 2 + 2 + 12 = 23 | 5 + 2 + 2 + 2 + 6 = 17 | 6 | 1:0, 2:0, 3:0, 4:0, 5:6 |
| 2240048 | 12 + 24 + 24 + 48 = 108 | 12 + 12 + 12 + 24 + 12 + 12 + 12 = 96 | 12 | 6:0, 7:0, 8:0, 9:12 |
| 2180002 | 1 + 2 + 5 + 4 = 12 | 1 + 2 + 5 + 4 = 12 | 0 | 10:0, 11:0, 12:0, 13:0 |
| 2570006 | 36 + 24 + 24 = 84 | 12 + 12 + 12 + 12 + 12 = 60 | 24 | 14:0, 15:0, 16:24 |
| 2570015 | 24 + 24 + 48 = 96 | 12 + 12 + 24 + 24 = 72 | 24 | 17:0, 18:0, 19:24 |

## Ten additional FIFO/posting cases

These are new scenarios derived from the fixture receipt quantities, not claims
about additional historical sales. Start each case with all receipts and no
sales, as of 2026-12-12. All fixture batches are unexpired on that date.
The paid quantity is allocated before the free quantity. `ref:paid/free` below
identifies the CSV `batch_ref`, not a generated database id or batch number.

| Case | Product | Paid | Free | Expected slices in FIFO order | Total left |
|---|---|---:|---:|---|---:|
| 1 | 2180003 | 5 | 0 | 1:5/0 | 23 - 5 = 18 |
| 2 | 2180003 | 6 | 0 | 1:5/0, 2:1/0 | 23 - 6 = 17 |
| 3 | 2180003 | 12 | 1 | 1:5/0, 2:2/0, 3:2/0, 4:2/0, 5:1/1 | 23 - 13 = 10 |
| 4 | 2240048 | 13 | 0 | 6:12/0, 7:1/0 | 108 - 13 = 95 |
| 5 | 2240048 | 37 | 0 | 6:12/0, 7:24/0, 8:1/0 | 108 - 37 = 71 |
| 6 | 2180002 | 3 | 0 | 10:1/0, 11:2/0 | 12 - 3 = 9 |
| 7 | 2180002 | 10 | 1 | 10:1/0, 11:2/0, 12:5/0, 13:2/1 | 12 - 11 = 1 |
| 8 | 2570006 | 40 | 0 | 14:36/0, 15:4/0 | 84 - 40 = 44 |
| 9 | 2570015 | 49 | 0 | 17:24/0, 18:24/0, 19:1/0 | 96 - 49 = 47 |
| 10 | 2570015 | 23 | 3 | 17:23/1, 18:0/2 | 96 - 26 = 70 |

Batches are deliberately inserted in reverse order to distinguish FIFO by entry
date from database insertion order. Repeated batch numbers remain separate
records. Allocation must leave stock/history unchanged; posting must persist
the expected batch quantities, product total and movement count. Fresh sessions
check saved results, and `check_stock()` verifies the history agrees.

## Atomic failure cases

1. Receive products 2180003 and 2240048. Attempt to remove 1 from batch reference
   1 (5 available) and 13 from reference 6 (12 available). The failed document
   must leave both products, every batch and the history unchanged.
2. Receive product 2570015. Post a removal of 24 from reference 17, then simulate
   a document-save error before commit. Rollback must restore all 96 units and
   leave only the original receipt movements.

Locked/expired batches and warning boundaries already have focused tests in
`tests/core/stock/test_allocation.py`; these golden cases complement them.
