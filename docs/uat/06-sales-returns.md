# 06 Sales returns

Rules from the SRS (FR-RET) and HANDOFF (WP08-B1). Start with a saved credit bill of 10 pieces at Rs 100.00 (net Rs 1,050.00).

| Step | Do this | Expect | Result |
|---|---|---|---|
| 1 | Return 2 pieces from that bill. | A return is saved with its own number. The return value is Rs 200.00. The 2 pieces go back into the same batch. | |
| 2 | Look at the GST on that return. | No GST is shown for a part return. GST is shown only when the whole bill comes back. **Pending Q27** (accountant: how GST on returns is recovered). | |
| 3 | Return the other 8 pieces on a second return. | Allowed: nothing more than was sold can come back. | |
| 4 | Try to return a third time. | Refused: nothing is left to return. | |
| 5 | Try a return dated before the bill, or after today. | Refused with a plain message. | |
| 6 | Try to edit or cancel the original bill. | Refused while an active return exists. | |
| 7 | Cancel the second return. | The 8 pieces leave stock again. The return stays listed as cancelled. Its number is not used again. | |
| 8 | Open the sales return register, notewise and ledger reports for the period. | Cancelled returns are not in them. The register has a row per return and a total. | |
| 9 | Open "sales less returns" for the period. | The net sales are the bills' net less the returns' net. | |
| 10 | Look at what a returned credit bill still owes. | Today the bill is still owed in full. This changes when credit notes are built. **Pending WP08-B3.** | |
