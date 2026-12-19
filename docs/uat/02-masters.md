# 02 Products, customers and suppliers

Rules from the SRS (FR-MST). Use made-up names.

| Step | Do this | Expect | Result |
|---|---|---|---|
| 1 | Add a company, a category, a tax code of 5% (2.5% CGST + 2.5% SGST) and a store. | Each is saved with a code. A repeated code or name is refused. | |
| 2 | Add a product with its company, tax code, packing, MRP, PTR and rates. | The product is saved. Its code does not change later. | |
| 3 | Search the product by part of its name, then by part of its code. | It is found by either. The list is sorted by name. | |
| 4 | Add a customer with no GSTIN. | Saved with a warning, not refused. | |
| 5 | Add a customer with a GSTIN of the wrong length. | Saved with a warning, not refused. | |
| 6 | Try to change a customer's code. | Refused: the code stays fixed. | |
| 7 | Add a supplier, a salesman, a route, a doctor and a bank account. | Each is saved. A bank and an account are one list with no repeated code or name. | |
| 8 | Delete a product that has never been used. | Deleted. | |
| 9 | Delete a customer, supplier or product that is already on a bill or purchase. | Refused with a plain message. | |
| 10 | Print the product list. | Sorted printed list of the masters. | |

**Pending Q:** Q8 (which fields a GST invoice must carry) and Q19 (customers outside Kerala) do not change these steps.
