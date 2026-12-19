# Handoff notes between Abhay and Aby

News that the other developer must act on. Read this file **at the start of every session, after pulling `develop`**.

**How it works**

- Every branch that creates something the other developer must know about adds an entry here, in the same branch. Examples: a new shared file, a new migration, a call to add, something to fix, a task that is now unblocked.
- Newest entries go at the top of each section.
- When you have done an item, change `[ ]` to `[x]` in your own branch, and add the date.
- Lasting rules belong in `AGENTS.md` and `CLAUDE.md`. This file is for news and to-dos.

---

## Questions and answers

Every question one developer has for the other is written here, so nothing is lost in chat.

- The person asked writes the answer on the **Answer** line, with the date, and pushes it in their own branch.
- An answer given in chat is written here too, by whoever hears it.
- Never delete an answered question. Never guess an answer: until the line is filled, the question is open.

### Questions for Aby (from Abhay)

A tick on an Answer line means Aby has replied. It does not mean the feature is built or a proposed split has been jointly approved.

**A1 (2026-12-12). Will you build the store master in WP03-B4?** It was left out of WP03-B2, which cannot be ticked until this is settled.
- [x] Answer: Yes. Aby will build the store master in WP03-B4. Confirmed by Aby on 2026-12-12.

**A2 (2026-12-12). Do you agree with tax rounding D17:** CGST and SGST each rounded to 2 decimals on every line? The bill calculation (WP07-B1) is already built this way.
- [x] Answer: Yes. Round CGST and SGST separately to 2 decimals on each line, then add them. Confirmed by Aby on 2026-12-12.

**A3 (2026-12-12). Can we drop WP17 (data migration) from the tracker?** The shop starts with an empty database (Q9).
- [x] Answer: Yes. Drop WP17 data migration from the tracker because the shop starts with an empty database. Confirmed by Aby on 2026-12-12.

**A4 (2026-12-12). Who builds opening stock entry and opening customer and supplier balances?** They are needed because the shop starts empty, and are not in the tracker yet.
- [x] Answer: Aby volunteers to build opening customer and supplier balances. Proposed split: Abhay builds opening stock entry. Aby approved this proposal on 2026-12-12; Abhay's agreement and the data rules below are still pending. This does not yet assign new tasks to either developer.

**A5 (2026-12-12). Should the shop be able to change the 30-day expiry warning?** It is fixed in code now. If yes, add an `urgent_expiry_days` setting.
- [x] Answer: Yes. Make the 30-day urgent expiry warning editable through settings. This replaces Aby's earlier request not to add the 30-day warning. Confirmed by Aby on 2026-12-12.

**A6 (2026-12-12). Did you want the 90-day and 30-day warnings only while billing, or in the expiry reports too?** Only billing is built.
- [x] Answer: Both billing and expiry reports should include the 90-day and 30-day warning levels. Confirmed by Aby on 2026-12-12.

**A7 (2026-12-12). When will the number generator (WP02-B2) and customers (WP04-B1) be ready?** Saving a bill (WP07-B2) needs both.
- [x] Answer: Working on it. Status provided by Aby on 2026-12-12; no completion date has been committed yet.

**A8 (2026-12-12). Where should opening (old unpaid) bills be stored, and which functions read them?** My receipt entry (WP09-B1) has to pay them as well as new bills (your B3).
- [x] Answer: Aby prefers separate opening-entry tables for old unpaid customer and supplier invoices, with shared service functions that let receipts, outstanding reports and ledgers read opening entries together with new documents. Preference confirmed by Aby on 2026-12-12. Exact models and function interfaces still need agreement with Abhay; this is not yet a jointly approved design or authorization to implement undecided rules.

**A9 (2026-12-12). Which task IDs do we use for opening stock entry and opening balances?** They are not in the tracker yet (B1). Should balances also come out of WP04-B1, so it can be ticked?
- [x] Answer: Aby prefers moving opening customer and supplier balances into a separate task assigned to Aby, leaving WP04-B1 for customer master details. Confirmed by Aby on 2026-12-12. Abhay and Aby still need to agree the tracker scope change and unused task IDs for opening balances and Abhay's opening-stock entry. This reply does not itself change the tracker scope or mark WP04-B1 complete. Opening-date and due-date rules remain undecided.

**A10 (2026-12-13). Do you agree with the rules marked NEW in `docs/TEAM_RULES.md`?** Say which ones you would change.
- [x] Answer: Yes. Aby agrees with all proposed rules marked NEW in `docs/TEAM_RULES.md`. Confirmed by Aby on 2026-12-13.

**Tracker review confirmation (2026-12-14, asked during this session):** WP04-B4 free offers (PR #89), WP06-B4 purchase orders (PR #107) and WP07-T1 golden bill tests (PR #83) are merged into develop and have successful GitHub Python 3.11 checks. No GitHub review approval is recorded. Has Abhay reviewed and approved these three in chat? This question records a request for confirmation, not an approval attributed to Abhay.
- [ ] Answer (Aby):

### Questions for Abhay (from Aby)

See the WP02-B2 numbering discussion under **For Abhay** below. Aby accepted Abhay's shared bill counter and yearly restart proposal on 2026-12-12 (D19). Client/accountant confirmation remains pending.

**B1 (2026-12-12). Opening balances: do you agree with the proposed ownership split?** Aby takes opening customer/supplier balances; Abhay takes opening stock. Please agree task IDs and add the tasks to the tracker together.
- [x] Answer: Yes. Aby builds opening customer and supplier balances; Abhay builds opening stock entry. We add the task IDs to the tracker together. (Abhay, 2026-12-12)

**B2 (2026-12-12). Opening-balance detail:** should the shop enter one total per customer/supplier or each individual unpaid old invoice? Please confirm the opening date, which invoice/reference/due-date fields are required, and how receipt allocation and aging should treat them. Aby's suggestion is individual unpaid invoices if old-bill allocation and aging are required; this is not an agreed rule yet.
- [x] Answer: Enter each unpaid old bill, not one total: its number, date and amount. Receipts pay the oldest first. The opening date and a due date are not decided yet. (Abhay, 2026-12-12)

**B3 (2026-12-12). Balance integration:** which models and service interfaces should opening entries use so customer receipts, supplier payments, outstanding reports and ledgers all use the same source of truth? The receipt/account modules are currently placeholders. Please agree the interface before either developer builds a separate balance calculation.
- [x] Answer: One shared place: receipts, outstanding lists and ledgers read the old bills along with new bills. We agree the models and functions before either of us builds a balance calculation. (Abhay, 2026-12-12)

**B4 (2026-12-12). Opening-balance controls:** how should duplicate entries, customer/supplier advances, corrections after payments, and setup permissions be handled? Please confirm what should be built initially and who checks the opening totals against the shop's records.
- [x] Answer: Refuse the same old bill twice for one party. No advances for now. An entry can be corrected only while nothing has been paid against it. Administrator only. The shop's accountant checks the opening totals. (Abhay, 2026-12-12)

**Aby's acceptance of B1-B4 (2026-12-12):** Aby approves Abhay's written answers on ownership, individual unpaid invoices, oldest-first receipt allocation, shared balance access, duplicate prevention, no initial advances, correction limits, administrator access and accountant verification. Aby's A8 and A9 choices remain as recorded above. Exact models/service interfaces, task IDs, the WP04-B1 scope change, and opening-date/due-date rules still need agreement; this acceptance does not supply those missing decisions or mark implementation complete.

**B5 (2026-12-12). WP04-B2 shared-file coordination: when can Aby start?** Aby plans to build supplier, salesman, doctor, bank and account masters. This will edit `pharmacy/db/models/masters.py`, extend `pharmacy/services/masters/parties.py` and add a migration. Please finish or coordinate any overlapping work first, then confirm the files are free, name the branch/commit Aby should pull and the latest migration head, and tell Aby when he can begin. WP04-B2 remains assigned to Aby; this request is for coordination, not reassignment.
- [x] Answer: Go ahead. Pull `develop` (`4cfd159` or newer): no open branch of Abhay's edits `masters.py` or `parties.py`. The head on `develop` is `wp04_customers`. `wp/07-bill-save-abhay` adds `wp07_bills` on top of it, so whoever merges second points their migration at the other one. (Abhay, 2026-12-12)

**B6 (2026-12-12). WP04-B2 master fields:** Please confirm the supplier fields beyond SRS FR-MST-09 (how many phone fields, and whether to retain legacy KGST/CST and interstate fields); whether the salesman's legacy `Place` is the SRS region/area; and the bank record fields and uniqueness rule (FR-MST-14 names banks but gives no code or field lengths). Account code/name lengths are documented as 8/50 in `legacy-schema.md`. Aby will wait for your answer before editing WP04-B2 code.
- **Asked by Aby; answer requested from Abhay.** This is not a question Abhay has asked Aby. Please write the confirmed field rules on the Answer line below, with the date.
- [x] Answer (Abhay, 2026-12-12), after checking the old program and its data:
  - **Supplier:** code (numeric, next number filled in, up to 10), name (required, up to 50), three address lines (50 each), one phone box (up to 50) and GSTIN. Warn if the GSTIN is missing or the wrong length, but save, as for customers. No KGST, CST or interstate fields: the old `KGSTNO` box holds the GSTINs, `CSTNO` is empty, and no screen uses `INTERSTATE`.
  - **Salesman:** legacy `Place` is the SRS region or area. Add one optional `area` field (up to 50).
  - **Bank and account:** one list for both (legacy `frmAddBank` saves into `ACCMASTER`, and receipts and supplier payments pick from it). Code (required, up to 8) and name (required, up to 50). Refuse a repeated code or name.

**B7 (2026-12-12). Will you take over WP04-B1 and WP04-B2 from Aby?** Aby requests that Abhay take responsibility for finishing both tasks: WP04-B1 customer service and its remaining balance/scope coordination, and WP04-B2 supplier, salesman, doctor, bank and account masters. Customer identity CRUD/search and tests already exist; salesman and doctor create/search prerequisites also exist. Please review and reuse that work, confirm whether you accept each task, and record the date below. If opening balances move into a separate task, please explicitly confirm who owns that task too. Update tracker ownership only after acceptance; neither task is marked complete by this request.
- [x] Answer (Abhay, 2026-12-12): Yes, I take over both WP04-B1 and WP04-B2. Opening customer and supplier balances move out of WP04-B1 into a separate task that stays yours (as in B1 and A9). Its task ID is still to be agreed.

**B8 (2026-12-12). WP06-B1 purchase prerequisites:** Aby has approved purchase-entry implementation. Please provide the merged supplier model/service interface from your WP04-B2 work and the migration head to build on; the latest fetched `develop` has no supplier model yet. Please also resolve the purchase IGST-selection question in your B6 handoff with Aby/the accountant, and confirm the written purchase discount/tax calculation and rounding rules before purchase totals are implemented. This is a prerequisite request, not a request to reassign WP06-B1.
- [x] Answer (Abhay, 2026-12-13): The supplier code is in `develop` (commit `98f2d5a`). Model: `Supplier` in `pharmacy/db/models/masters.py`. Service: `pharmacy/services/masters/suppliers.py` (`SupplierDetails`, `next_supplier_code`, `create_supplier`, `update_supplier`, `delete_supplier`, `search_suppliers`, `supplier_warnings`). Build your migration on `wp04_parties`. **Still open:** how purchases pick IGST (to check with the accountant) and the written discount, tax and rounding rules. This answer does not settle them, so please do not build purchase totals on a guess.

**B9 (2026-12-13). WP04-B4 shared-file coordination:** Aby is ready to start free offers and plans to edit `pharmacy/db/models/masters.py`, register the model if needed, and add a migration. Are these files free from your WP04-B2 work? Please confirm the branch/commit Aby should pull and the latest migration head before he begins. Record your reply below. This request does not itself confirm that the files are free.
- [x] Answer (Abhay, 2026-12-13): Yes, the shared files are free. WP04-B2 is merged. Pull `develop` (commit `98f2d5a`); the latest migration is `wp04_parties`. My next job, WP09-B2, will also need a migration. Whichever of us merges second points theirs at the other's.

**B10 (2026-12-13). D5 backup retention:** Aby approves keeping the latest 12 Google Drive backups, configurable in Settings. Do you agree, so the joint decision can be closed?
- [x] Answer (Abhay, 2026-12-13): Yes, keep the latest 12 Drive backups, changeable in Settings. Recorded as D5 in `DECISIONS.md`.

**B11 (2026-12-13). D13 legacy reference setup:** Aby confirms he does not have the legacy VB6 source on his PC. Please help provide and set up a read-only reference copy containing the source files (`.frm`, `.bas`, `.cls`, `.vbp`), excluding `.MDB` files and client data. Share it privately outside Git, confirm where Aby should keep it, and confirm whether your own read-only copy is ready. D13 remains open until the copies are available and verified.
- [x] Answer (Abhay, 2026-12-13): Yes. I will share the source files (`.frm`, `.bas`, `.cls`, `.vbp`) with you privately, not through Git, with no `.MDB` files or client data. Keep them in any folder outside the repository and set it to read only. The files are not sent yet, so D13 stays open.

**B12 (2026-12-13). WP06-B1 purchase-entry proposal and calculation rules (follow-up to B8):** Aby supports the workflow below as a proposal and asks you to review it and confirm the accounting rules with the accountant where needed before purchase code is implemented.

- The user selects `CGST + SGST` or `IGST` to match the supplier's invoice, and enters purchase rates and applicable discounts. Please confirm whether this explicit selection is sufficient and what validation is required.
- The software calculates taxable amounts, tax and totals using fixed, agreed rules. Please specify whether purchase rates include or exclude tax; which item/line/bill discounts are supported; whether discounts are percentages or amounts; their application order; and whether each discount reduces the taxable value.
- The user enters the supplier's invoice total, and the software shows the difference from its calculated total. Please confirm what happens on a mismatch: warning, refusal, or an explicit adjustment, and whether any difference limit applies.
- Show any permitted rounding as a separate adjustment. Please specify the rounding mode and precision for discounts, each tax component and document totals, whether rounding happens per line or per document, and whether the final total retains paise or rounds to whole rupees. Do not assume the sales whole-rupee rule applies to purchases.
- Please provide one worked CGST/SGST example and one IGST example with discounts and rounding, using fictional values, so the implementation and tests have agreed expected amounts. Record your confirmed answers below; identify any accountant questions that remain open.

**Aby's proposed rules (2026-12-13), for Abhay's review:**

| Item | Aby's recommendation |
|---|---|
| Tax selection | User selects CGST + SGST or IGST to match the supplier invoice and applicable treatment. |
| Tax rates | User selects the applicable GST rate. |
| Purchase discount | Support a percentage or a fixed amount. |
| Discount application | Apply the discount before GST; calculate tax on the discounted taxable value. |
| Precision and final rounding | Calculate monetary amounts to 2 decimals and round the final invoice total; the exact rounding points and final precision still need confirmation below. |
| Invoice total | Compare the calculated total with the supplier's entered invoice total. |
| Rounding difference | Show a separate rounding adjustment. |

**Fictional example supplied by Aby:** product amount Rs 10,000.00; 10% discount Rs 1,000.00; taxable value Rs 9,000.00. At 18% GST, CGST 9% is Rs 810.00 and SGST 9% is Rs 810.00, or IGST 18% is Rs 1,620.00. Either calculation gives Rs 10,620.00 before any rounding adjustment. This illustrates the arithmetic, not a decision about which tax treatment applies to a particular purchase.

**Please explicitly confirm the remaining details:**

- Are purchase rates tax-exclusive, or must tax-inclusive rates also be supported?
- Are discounts per line, per invoice, or both? If both, what is their order and how is any invoice discount allocated to taxable lines/rates? Proposed control: select percentage or fixed amount for each discount and reject a discount greater than the amount being discounted.
- Is half-up rounding to 2 decimals applied to each discount and each tax component on each line? What are the remaining document-level rounding points?
- Does the final invoice total retain 2 decimal places or round to whole rupees?
- What happens when the calculated total differs from the supplier invoice? Proposed behavior: display the difference and require an explicit permitted adjustment, keeping the supplier total and rounding adjustment separately recorded. Please define any permitted limit and whether saving a mismatch warns or is refused; tax amounts should not be silently changed to force agreement.
- The example above has no fractional-paisa or final-rounding boundary. Please add an agreed example covering those boundaries and confirm both tax modes before we implement the calculations.

Aby's support is for this proposed workflow, not confirmation of the unresolved calculation rules. Purchase calculations remain pending your answer; no purchase code is changed by this request.
- [x] Answer (Abhay, 2026-12-13): Build to the rules below. The two points marked **to confirm** may still change, so keep them easy to change.

  What the old program did: on a copy of the old data, every purchase (129 this year, 178 last year) was saved as quantity x purchase rate. No GST, line discount or round-off was entered on any of them, so there is no old rule to copy.

  - **Tax type:** the user picks CGST + SGST or IGST for each invoice. Pre-select it from the supplier's GSTIN (starting `32`, Kerala: CGST + SGST; another state: IGST) and let the user change it. With no GSTIN, pre-select CGST + SGST.
  - **Rates:** entered before GST; tax is added on top. No tax-inclusive mode. **To confirm with the shop.**
  - **Discounts:** per line only, as a percentage or a fixed amount, taken off before tax. Refuse a discount larger than the line amount. No whole-invoice discount for now (ask the shop whether any supplier gives one).
  - **Rounding:** on every line, round the discount, CGST, SGST and IGST each to 2 decimals, half up. The invoice total keeps paise; do not round it to whole rupees.
  - **Mismatch:** the user types the supplier's invoice total. A difference of up to Rs 1.00 is shown and saved as a separate rounding adjustment. A larger difference refuses the save until the lines are corrected. Tax amounts are never changed to force agreement. **The Rs 1.00 limit is to confirm with the accountant.**
  - **Other charges** (freight and the like): one optional amount added after tax, as the old screen had. The mismatch check includes it.
  - **Worked example** (made-up figures), 7 x Rs 33.35, 5% discount, 5% GST: goods 233.45; discount 11.6725 -> 11.67; taxable 221.78. CGST 2.5% 5.5445 -> 5.54 and SGST 5.54, total 232.86; supplier total 233.00, adjustment +0.14. IGST 5% 11.089 -> 11.09, total 232.87; adjustment +0.13. Exact half: a 5% discount on 233.50 is 11.675 -> 11.68.

**B13 (2026-12-13). WP06-B2 entry-date and numbering policy:** Aby requests your confirmation before enabling changes to a purchase's entry date. Should an edited purchase keep its issued number and stay within its original financial year, as billing does? If a date may cross financial years, please specify what happens to the issued number and references. Until answered, the draft edit implementation keeps the original number and entry date; edits to the entry date are unavailable.
- [x] Answer (Abhay, 2026-12-13): Same rule as editing a bill. The purchase keeps its issued number, and the entry date can change only within the same financial year. Refuse a date in another year.

**B14 (2026-12-13). WP06-B2 cancellation migration coordination:** The draft needs a new migration adding `purchase_headers.is_cancelled` as a non-null boolean with a false default for existing purchases. The current base is `wp06_purchase`; no merged migration will be edited. Please confirm whether the migration files are free and whether another migration must precede this one. Aby requests this coordination in the handoff; recording it here does not claim that the chat announcement required by AGENTS.md section 3 has been delivered.
- [x] Answer (Abhay, 2026-12-13): Yes, go ahead. No open branch of Abhay's has a migration, so the migration files are free and nothing has to come first. Build on `wp06_purchase`.

**B15 (2026-12-13). WP06-B3 migration coordination:** Aby is preparing purchase return and cancellation. This needs new return header/line tables in `pharmacy/db/models/purchase.py` and a new migration after the current head `wp06_purchase_changes`. Are the migration files free, and must another migration precede this one? This written request does not claim that Aby has delivered the chat announcement required by AGENTS.md section 3.
- [x] Answer (Abhay, 2026-12-14): Yes, the migration files are free and nothing has to come first. Build after `wp06_purchase_changes`. You have two new migrations (returns and orders): the second one to merge follows the first.
- Implementation coordination (Aby, 2026-12-14): Aby explicitly instructed proceeding on Abhay's written B15 clearance without another coordination request. A separate chat announcement is not claimed here.

**B16 (2026-12-13). WP06-B3 return rules:** FR-PUR-04 specifies return and cancellation but does not define purchase linkage or valuation. Proposed for review: select lines from an active purchase, limit returned paid/free quantities to the remaining original quantities, preserve historical batch/price/tax snapshots, use a separate purchase-return number series, and refuse a second cancellation. Please confirm whether linking to an original purchase is required; how partial returns allocate a fixed line discount and rounding; whether other charges can be returned; and whether active returns block editing/cancelling the source purchase. No return valuation or source-purchase restrictions are implemented pending confirmation.
- [x] Answer (Abhay, 2026-12-14):
  - **Linking:** required. A return is made against an active purchase, and cannot be more than the quantity still left on it.
  - **Fixed line discount on a partial return:** split in proportion to the quantity returned, rounded to 2 decimals (half up). The last return takes what remains. **To confirm with the accountant**, so keep it easy to change.
  - **Other charges** (freight and the like): not returned.
  - **Source purchase:** while it has an active return, it cannot be edited or cancelled. Cancel the return first.
- Additional implementation approval (Aby, 2026-12-14): allocate the original saved discount and GST components in proportion to returned paid quantity, round half up through `money.py`, cap each allocation at the remaining component, and let the final paid return take the remaining paise. Free goods carry no value or tax. Exclude freight/other charges and the original supplier-invoice adjustment. This is Aby's explicit approval, not an answer attributed to Abhay; the fixed-discount rule still awaits accountant confirmation.
- Product-only value approval (Aby, 2026-12-14): Aby subsequently approved excluding GST from the return/refund value. For newly saved WP06-B3 supplier returns, header `net` and line `total` equal the product value after the allocated original discount (`taxable`). Allocated CGST/SGST/IGST and original rates remain separate reference information; they are not added to the return value. This supersedes the earlier GST-inclusive return totals, without changing original purchase invoices or rewriting existing saved return amounts. Customer cash refunds belong to the unbuilt WP08-B1 sales-return workflow.

**B17 (2026-12-13). WP06-B4 purchase-order scope:** FR-PUR-05 specifies an order to a company with print; the tracker also requires status and cancellation. Proposed for review: order date, company, optional notes, and product lines with positive whole-number quantities; products belong to the selected company. Quantity-only orders, without prices, tax, stock posting or purchase conversion. A separate financial-year purchase-order counter follows D19. Status is OPEN or CANCELLED; cancellation retains the document and number, and repeated cancellation is refused. Save company name, product name and packing snapshots for A4 print data. Please confirm this scope, whether edits/additional statuses are needed, and whether WP06-B4 requires an actual A4 PDF as well as print data. These are proposals, not agreed business rules.
- [x] Answer (Aby, 2026-12-13): Confirmed the proposed initial scope: quantity-only orders with date, company, notes and product quantities; OPEN/CANCELLED status; a separate yearly counter; saved company/product name and packing snapshots; and A4 printing. No price fields, editing or additional statuses were requested. Abhay's migration coordination remains separate under B18.

**B18 (2026-12-13). WP06-B4 migration coordination:** Purchase orders need new tables in `pharmacy/db/models/purchase.py` and a new migration after the latest merged head (currently `wp06_purchase_changes`). Are migration files free, and must another migration precede this one? Aby must announce migration edits in chat before implementation. B15 concerns purchase returns and does not clear this task.
- [x] Answer (Abhay, 2026-12-14): Yes, the migration files are free and nothing has to come first. Build after `wp06_purchase_changes`, or after your returns migration if that merges first.
- Coordination (Aby, 2026-12-14): Aby confirmed in chat that he has told Abhay before starting the WP06-B4 migration edits.

**Aby's WP06-B2 price choices (2026-12-13):** Cancellation restores all four latest prices from the active purchase with the newest entry date, then highest purchase number and last line for that product. If none remains, keep current prices. Editing always applies prices from the edited lines, even if a newer purchase exists. Removing a product from an edited purchase keeps that product's current prices. These are Aby's explicit choices for implementation/review, not answers attributed to Abhay.

---

**B19 (2026-12-14). WP06-B5 supplier payment report:** This branch supplies the payment save/cancel/read/search services and outstanding balances. The payment-entry report mentioned under WP09-B3 is not implemented. Should Aby build it later under WP12-B3, or should Abhay build it using `search_payments()`?
- [x] Answer (Abhay, 2026-12-15): Abhay builds the supplier payment report, using `search_payments()`, as part of WP09-B3.

**B20 (2026-12-14). WP06-B5 supplier debit-note amount:** Please confirm whether a supplier debit note's full amount Rs 1,000, discount Rs 100 and final amount Rs 900 should reduce the debt by the Rs 100 discount or by the Rs 900 final amount. The earlier discussion described the discount-only interpretation as proposed. Debit-note models/services/deductions remain unbuilt pending the confirmed rule; the payment work does not decide it.
- [x] Answer (Abhay, 2026-12-15): the debt reduces by the Rs 100 discount only (the earlier proposal). This is Abhay's decision, not yet confirmed by the shop's accountant; build debit notes on it and mark the code `# ASSUMPTION B20`.

**WP08-B1 customer-refund clarification (2026-12-14):** Should GST be refunded on partial returns or on a full return completed over multiple visits?
- [x] Answer (Aby, 2026-12-14): A partial return refunds only the returned product value after discounts, excluding GST. GST is included only when the entire original quantity is returned together. Buying 100 and returning 5 refunds those 5 without GST; returning all 100 together includes GST. Returning 5 first and the remaining 95 later excludes GST on both returns; there is no later GST catch-up. These are Aby's explicit rules, not an answer attributed to Abhay.

**WP08-B1 full-return scope (2026-12-14):** Does "everything returned together" mean the whole original bill, one product across batches, or one bill line?
- [x] Answer (Aby, 2026-12-14): Option 1: the whole original bill. GST is included only when every item from that bill is returned together, with no earlier active returns from the bill. Returning all units of just one product or one batch line is still a partial bill return and excludes GST. This clarifies the grouping for the existing rule; shop/accountant confirmation, bill-discount/rounding allocation and the WP08 migration announcement remain pending. No return-service code is changed by this answer.

**WP08-B1 shop/accountant confirmation (2026-12-14):** Has the shop or accountant confirmed the exact customer-refund rule above, including no GST catch-up across separate returns?
- [x] Answer (Aby, 2026-12-14): Yes. Aby reports that the shop or accountant confirmed partial returns exclude GST and only a full original-bill return made together includes GST. The worked example was a Rs 1,050 bill (Rs 1,000 product value plus Rs 50 GST): returning 5 of 100 refunds Rs 50; returning all 100 together refunds Rs 1,050; returning 5 and then 95 refunds Rs 1,000 in total without GST catch-up. This resolves the customer-refund confirmation pending above; it does not confirm the separate supplier-return GST rule. Bill-discount/rounding allocation and the WP08 migration announcement still await Aby's answers.

**WP08-B1 bill-discount and rounding allocation (2026-12-14):** May the original bill discount and rounding adjustment be shared proportionally across returns so refunds reflect what the customer paid?
- [x] Answer (Aby, 2026-12-14): Approved. Calculate refunds from the original saved amounts after discounts, allocate the original bill discount and rounding adjustment proportionally, use half-up rounding through `money.py`, and give the final return any remaining paise. This resolves the allocation question above. The confirmed whole-bill GST eligibility rule still applies. The WP08 migration announcement has not yet been confirmed; no application code or migration has been changed.
- Clarification (Aby, 2026-12-15): approved splitting the bill discount and rounding by each line's original saved product value before GST, with the last paid line receiving any remaining paise. Example: Rs 60 and Rs 40 items share a Rs 10 discount as Rs 6 and Rs 4. Bills whose allocation makes a product value negative show a review message until their rule is agreed. Aby also approved a bill-service guard against editing/cancelling a bill with an active return, and selected return-value recording plus stock restoration only; credit-note settlement and actual cash refunds remain separate work. Aby has not yet announced the sales-return migration/model-registration edits in chat, so those shared files remain untouched.

**B21 (2026-12-15). WP08-B1 sales-return migration coordination — please answer Yes or No:** Aby plans to finish sales returns linked to original bills, with saved return records, stock posting and tests, using the refund rules confirmed above. This needs a new migration in `alembic/versions/` and model registration in `pharmacy/db/models/__init__.py`. Are these shared files free from your work so Aby can begin? If Yes, please also name any migration that must precede this one; if No, please say which work Aby must wait for. This question does not itself confirm shared-file availability or replace Aby's required chat announcement.
- [x] Answer (Abhay, 2026-12-15; written here 2026-12-16): Yes, the shared files are free. The sales-return migration must follow `wp06_supplier_debit_notes`, the only head on `develop` now.
- Follow-up from Aby (2026-12-16): Thank you for confirming the files are free. The calculator is finished, and Aby is ready to implement saving sales returns and restoring stock. Aby will write the new migration after `wp06_supplier_debit_notes` and update model registration; this is not a request for you to write the migration. Are the shared files still free, with no new overlapping work? Please answer **Yes or No**; if No, name the work to wait for. This records the coordination request in Markdown and does not claim a separate chat announcement has been delivered.
- [x] Follow-up answer (Abhay, 2026-12-16, copied from his dated For Aby entry): Yes, the shared files are still free. The sales-return migration follows `wp06_supplier_debit_notes`.

**B22 (2026-12-15). WP04-B4 free-offers approval — please answer Yes or No:** Abhay, have you reviewed and approved WP04-B4 (PR #89, `5f51de2`)? The implementation is merged and its CI passed, but your approval has not been confirmed in the records. If Yes, please record your approval and its date below. If No, please review it and confirm whether you approve it, or list any changes needed. WP04-B4 stays unticked until your approval is confirmed.
- [x] Answer (Abhay, 2026-12-15; written here 2026-12-16): Yes, I approve WP04-B4 (PR #89).

**B23 (2026-12-15). WP06-B4 purchase-order approval — please answer Yes or No:** Abhay, have you reviewed and approved WP06-B4 (purchase orders, PR #107)? It is merged and its GitHub Python 3.11 checks passed, but your approval is still unrecorded. Please answer **Yes or No**. If Yes, record your approval and its date below. If No, please review it and confirm whether you approve it, or list any changes needed. WP06-B4 stays unticked until your approval is confirmed.
- [x] Answer (Abhay, 2026-12-16): Yes, I approve WP06-B4 (purchase orders, PR #107).

**B24 (2026-12-15). WP07-T1 golden-bill-test approval — please answer Yes or No:** Abhay, have you reviewed and approved WP07-T1 (golden bill tests, PR #83)? It is merged and its GitHub Python 3.11 checks passed, but your approval is still unrecorded. The tests cover all 20 anonymised bills and 39 lines. Please answer **Yes or No**. If Yes, record your approval and its date below. If No, please review it and confirm whether you approve it, or list any changes needed. WP07-T1 stays unticked until your approval is confirmed.
- [x] Answer (Abhay, 2026-12-16): Yes, I approve WP07-T1 (golden bill tests, PR #83).

**B25 (2026-12-16). WP10-B1 expiry-claim rules and migration coordination:** Aby requested the stock effect, valuation, expiry eligibility, quantity limits, adjustment behaviour and shared-file order before implementing claim entry, editing, adjustment, cancellation and copy data (FR-CLM-01).
- Earlier partial answer (Aby, 2026-12-16, recorded on `wp/10-expiry-claims`): claim entry records the request without changing stock; stock removal stays in WP10-B2. Initial value is the saved purchase rate times quantity without GST. The earlier proposal to adjust quantities/prices through adjustment is superseded by Abhay's answer below.
- [x] Answer (Abhay, 2026-12-16, copied from his dated For Aby entries): allow any batch, whether expired or not. Quantities are positive whole numbers. Warn above batch stock without blocking, and ignore other claims. Adjustment marks or unmarks whole lines. Editing changes quantities/prices and is refused while any line is adjusted. Cancellation retains a marked-cancelled claim and is refused while any line is adjusted. Shared files are free after sales returns, and the claims migration follows the sales-return migration. These are Abhay's decisions, pending shop confirmation, so use `# ASSUMPTION B25`.
- Implementation coordination (Aby, 2026-12-16): after asking to check Abhay's written answer, Aby explicitly authorized proceeding with the code if it was answered. Implementation proceeds on the recorded B25 clearance under that instruction. A separate chat announcement is not claimed by this record.

**B26 (2026-12-16). WP10-B2 expiry return to company and damage entry — answers requested from Abhay**

Aby asks you to confirm all the rules below before implementing FR-CLM-02 and FR-RET-06. The tracker already requires stock reduction and reversal on expiry-return cancellation. B25 covers claim requests and adjustment flags. Please review `FrmRetToCompany`, `FrmGReturnCancel` and `frmdmgentry` in your read-only legacy source, answer each topic with the date, and identify any answer requiring shop/accountant confirmation. These questions propose no approved defaults.

1. **Links to claims and adjustment flags.** Must every company-return line link to an active claim line, or may the user select a batch directly? If linked, may a claim be returned in parts or through several return documents? Does saving or cancelling a return mark/unmark claim lines as adjusted, and may an already adjusted claim line be returned? While returns exist, must editing/cancelling the source claim be blocked?
   - [x] **Answer (Abhay, 2026-12-18):** Optional link. The old screen had none. Allow a link to a claim line, and a claim line may be returned in parts and over several returns. Saving or cancelling a return does NOT mark claim lines adjusted (that stays the manual step in B25). No block on editing a claim for now. Pending shop confirmation; mark with `# ASSUMPTION B26`.
2. **Batch eligibility and quantities.** Must company-return stock be expired on the document date? Are unexpired, no-expiry and locked batches allowed? Beyond the existing available-stock limit, must quantities be capped by remaining claim quantities or earlier returns? Are paid/free quantities entered separately? For damage entries, are quantities positive whole numbers and may locked batches be written off?
   - [x] **Answer (Abhay, 2026-12-18):** Any batch with stock, expired or not, locked or not. Quantities are whole numbers above 0 and not above the batch stock (refuse, as in the old screen). Paid and free quantities are entered separately. Damage entry: same rules, locked batches allowed. Pending shop confirmation; mark with `# ASSUMPTION B26`.
3. **Saved prices, values and taxes.** For each document type, which rate is used — the saved claim rate, the original purchase-line rate, the current batch purchase rate, or a user-entered rate? Are GST and discounts included, excluded or saved separately? How are partial-return values and remaining paise allocated? Does a damage entry require a monetary total, or quantities and reference prices only?
   - [x] **Answer (Abhay, 2026-12-18):** Use the batch's saved purchase rate and let the user change it. Save the CGST, SGST and IGST rates on each line and show GST separately; do not add it to the value. The last line takes the remaining paise. Damage entry keeps quantity and rate for reference and has no money total. Pending shop confirmation; mark with `# ASSUMPTION B26`.
4. **Number series and stock-history reasons.** Please confirm separate financial-year counter names for company returns and damage entries, following D19. Which stock-history reasons identify each type? `Reason.DAMAGE` already exists, while there is no company-return reason. These documents must remain distinguishable from supplier purchase returns and customer sales returns.
   - [x] **Answer (Abhay, 2026-12-18):** Separate financial-year counters for company returns and damage entries (D19). Add a new stock reason for company returns. Use the existing `Reason.DAMAGE` for damage. Keep both apart from purchase and sales returns.
5. **Cancellation and editing.** Expiry-return cancellation must restore stock. Are there additional restrictions after a company settles the return or a linked claim is adjusted? Does damage entry support cancellation that restores stock? May either document be edited, or must it be cancelled and re-entered? Please confirm that cancelled records and issued numbers are retained.
   - [x] **Answer (Abhay, 2026-12-18):** Cancelling restores stock and keeps the record and its number. Editing means cancel and enter again (the old screen deleted and rewrote). Damage entries: the old screen had no cancel; we allow cancel that restores stock, with the same rules. Pending shop confirmation; mark with `# ASSUMPTION B26`.
6. **Dates and source-document changes.** Must a return date be on or after its claim or original purchase date? Are earlier-day entries allowed? If editing is supported, may the date change within the original financial year? Which source documents must be protected against editing or cancellation while an active company return exists?
   - [x] **Answer (Abhay, 2026-12-18):** Return date on or after the batch's purchase date and not after today, within one financial year. Block editing or cancelling a source claim while an active company return links to it.
7. **Damage-entry scope and fields.** Please confirm how stock damage entry under WP10-B2 differs from the customer damage/expiry/breakage return under WP08-B2, so the two tasks share the intended stock behaviour. Does damage entry belong to one company? Which fields are required besides date, batch and quantity, such as reason or salesman? Is any customer, bill or supplier link required?
   - [x] **Answer (Abhay, 2026-12-18):** Damage entry is the shop's own stock write-off: date, batch, quantity, rate, with no company, customer, bill or reason in the old screen. Customer returns of damaged goods are WP08-B2 and separate.
8. **Copies, reports and accounting effects.** Which columns and filters must the expiry-return report show, and is copy data needed for both document types? Does a company return change supplier dues, create a credit/debit note, or only record value and stock pending separate settlement work? Please confirm any accounts/tax reporting integration needed in this task.
   - [x] **Answer (Abhay, 2026-12-18):** Report by date and company with a reprint copy for both documents. Value and stock only: no change to supplier dues and no debit or credit note (the old return was a supplier debit note; that settlement is separate later work). No accounts or tax reporting in this task. Pending shop confirmation; mark with `# ASSUMPTION B26`.
9. **Shared-file coordination.** Are `pharmacy/db/models/claims.py`, `pharmacy/db/models/__init__.py`, `pharmacy/services/numbering.py`, `pharmacy/services/stock/posting.py` and `alembic/versions/` free for this work? The current merged migration head is `wp10_expiry_claims`. Please confirm whether it remains the correct base or another migration must precede WP10-B2. This question records coordination and does not claim a separate chat announcement was delivered.
   - [x] **Answer (Abhay, 2026-12-18):** Yes, all those shared files are free. Base the migration on the current head, `wp14_drive_backups` (check `alembic heads` first).

**B27 (2026-12-19). Please review and approve these built tasks (Aby).** Each is merged into `develop`. I tick a task only after your approval is recorded on its line below. Write **Approved** or the changes you need, with the date.

Phase 2
- [ ] **WP08-B1 Sales return** (`services/returns/sales_returns.py`). Check the two fixes you asked for on 2026-12-16: dates before the bill or after today are refused, and `CLAUDE.md` and `AGENTS.md` list the calls. Answer (Abhay): **Approved** (2026-12-19). Both fixes are in and tested (date before the bill or after today refused; calls listed in `CLAUDE.md` and `AGENTS.md`). Please tick it.
- [ ] **WP10-B1 Expiry claims** (`wp10_expiry_claims`). Built on your B25 answers; the code is marked `# ASSUMPTION B25`. Answer (Abhay): **Approved** (2026-12-19). Reviewed line by line; the B25 assumptions are marked. Optional: refuse a claim date after today (see my review note of 2026-12-18). Please tick it.

Phase 3
- [ ] **WP14-B4 Local backup and restore** (`services/backup/local.py`). Answer (Abhay): **Approved** (2026-12-19). Reviewed line by line. Please confirm that any user may start a local backup (see my note). Please tick it.
- [ ] **WP14-B5 Google Drive connect** (`services/backup/gdrive.py`). The live account check also needs the private OAuth file (D3). Answer (Abhay): **Approved as code** (2026-12-19). Reviewed line by line. Do not tick until the live Google check passes: I still have to give you the private Desktop OAuth file (D3).
- [ ] **WP14-B6 Encrypted Drive upload** (`services/backup/crypto.py`, `wp14_drive_backups`). The real-account check also needs the private OAuth file. Answer (Abhay): **Approved as code** (2026-12-19). Reviewed line by line; I also built retention and restore on it (WP14-B7, B8). Do not tick until the live Google check passes (D3). Suggestion: a minimum password length.

Phase 1, also waiting
- [ ] **WP06-B3 Purchase return.** Your two fixes are merged. I also refuse return dates after today, on `wp/06-return-no-future-date`. Answer (Abhay): **Approved** (2026-12-19), including the new "cannot be after today" check, which I read with its tests. Please tick it.
- [ ] **WP06-B5 Supplier payment and debit note.** Your two fixes are merged (backdated note, empty note). Answer (Abhay): **Approved** (2026-12-16 and again 2026-12-19). Both fixes are in with tests. Please tick it.

**B29 (2026-12-19). WP12-B1 stock reports: please check the columns against the old program (Abhay)** (restored: this text was lost in a merge)

`reports/stock.py` is built from the SRS list and the old register's rule (value at the product's latest purchase rate). The old forms (`frmrptstreg`, `frmrptstockled`, `frmrptstockreg`, `frmrptstval`, `frmstocksales`) are not on Aby's PC, so these points are assumptions.
1. **Value basis.** Latest purchase rate of the product times quantity, for the closing register and the division valuation. Should it be the batch purchase rate instead? The two differ when batches were bought at different rates.
   - [x] Answer (Abhay): The old program uses two rules. The closing register values stock at the product's latest purchase rate: keep yours as built. The valuation report uses each batch's own rate, with a choice of purchase rate or sale rate: change the division valuation to that. (Abhay, 2026-12-19)
2. **Stock and sales status (`frmstocksales`).** Built as the BR-10 figures (opening two months ago, last month, opening, last month's sales) beside stock now. Is that what the old form shows?
   - [x] Answer (Abhay): No. The old form shows, per product: closing stock, its value (batch stock x batch purchase or sale rate), sales quantity, free and sales value for the chosen dates, then the sales quantity of each of the two months before the start date. Optional: days to the nearest expiry, and an order quantity. Order from past months = average of the two months x the typed factor, less current sales, less stock. Order from current sales = sales x the factor, less stock. Change to these columns. (Abhay, 2026-12-19)
3. **Closing register.** Leaves out products with no stock. Should it list them with 0?
   - [x] Answer (Abhay): The old closing register lists every product, including those with no stock. List them with 0. (Abhay, 2026-12-19)
4. **Matching the old totals.** "Done when" needs the old valuation for the same data. Can you give a sample report (anonymised) to compare?
   - [ ] Answer (Abhay): Not yet available. I have to get one printed valuation report from the shop, with names removed. Still open. (Abhay, 2026-12-19)

**B30 (2026-12-19). WP12-B2 batch, expiry and zero-stock reports: rules requested from Abhay**

Built in `reports/batches.py` from the SRS list, with these assumptions. The old forms (`FRMRPTBATCH`, `frmrptprodbatch`, `frmrptnonmoving`, `frmrptshortexpiry`, `frmrptexpiry`, `Form2`) are not on Aby's PC.
1. **Zero-stock reset (`Form2`).** Not built, because nothing says what it does. Does the old form set every product's stock to 0, write off negative stock, or something else? In the new program stock is the total of the batches, so a reset would need a stock posting with a log row. Please say what it should do.
   - [x] Answer (Abhay): It is not a reset. The old form is a report, "Zero stock items tried to bill": each product and how many times someone tried to bill it with no stock. Do not build a reset. The report needs billing to count those tries, which the new program does not do. Whether the shop wants it is still open; if yes, I add the count in billing. (Abhay, 2026-12-19)
2. **Non-moving.** Built as: stock above 0 and no sale in the chosen dates, with the last sale and the nearest expiry shown. Is that the old meaning, and are the dates chosen on the screen?
   - [x] Answer (Abhay): The old program lists batches with stock that were entered at least N days ago, whether or not they sold, with invoice, entry date and value at the batch purchase rate, grouped by company. Keep your "no sale in the chosen dates" rule and add those columns. (Abhay, 2026-12-19)
3. **Expiry levels.** Expired (before today), Urgent (within `urgent_expiry_days`) and Short (within `expiry_warning_days`), the same test as billing. Should the short-expiry and expiry reports (`frmrptshortexpiry`, `frmrptexpiry`) be one report with a level column, as built?
   - [x] Answer (Abhay): The old program has two reports: (a) batches expiring within a typed number of days, expired ones included, with supplier and invoice; (b) per product, quantities due within 30, 31-150, 151-180 and 181-210 days, and expired 45-90 days ago and over 90 days ago. Keep one report with the level column, and add a days box, supplier and invoice. Whether the shop uses the day-range report is still open. (Abhay, 2026-12-19)
4. **Short items (`frmrptshortitems`).** Built as products below their reorder level. It is not in the tracker line for WP12-B2 but is in FR-STK-08. Is that right?
   - [x] Answer (Abhay): No. The old "Short items" form is an expiry list: batches expiring between two chosen dates (and those with no expiry), with supplier and invoice. Keep your reorder-level report, because FR-STK-08 asks for it, but it is not that form. (Abhay, 2026-12-19)

**B31 (2026-12-19). WP12-B3 remaining report rules requested from Abhay**

The purchase register, purchase item ledger, purchase return ledger and supplier-wise purchase totals are built in `reports/purchase.py`. Purchases use entry dates, following `tax.bought_lines`; returns use return dates. Saved amounts are summed in Python. Please confirm the remaining reports before Aby implements their business rules. The old forms are unavailable on Aby's PC.

Aby confirmed on 2026-12-19 that the remaining reports should wait for Abhay's B31 answers. Excess and shortage ledgers also await WP08-B5's document APIs.

1. **Free offers, free comparison, free ledger and customer-wise free offers.** Which reports list dated offer-master records, and which list actual free quantities on purchase or bill lines? What quantities does the comparison compare? Please confirm grouping, date filters, treatment of returns, and whether expected free quantities are calculated per bill, line or whole period. Overlapping offers are returned individually by the existing offer service, so please confirm how the comparison handles them.
   - [x] Answer (Abhay): Old program: "Free Offers" lists the offer records (product, from, to, for how many, how many free). "Free Comparison" is unfinished and prints nothing. "Free Ledger" shows by company the opening, purchased and sold free quantities, closing, and value at the latest purchase rate. The customer-wise report shows actual free quantities on bills, by date, company and division, with a "free only" choice. Build the offer list, the free ledger (opening = free bought less free given before the start date; returns not counted) and the customer-wise list from actual bill lines. Do not build the comparison. No expected-free calculation. (Abhay, 2026-12-19)
2. **Sales-purchase-stock report (`FrmRptSalesPurcStock`).** Can the existing `stock.register_table` supply this report, with opening, paid/free purchases, returns, paid/free sales, other movements and closing stock? If it needs a separate layout, please confirm columns and value bases from the old form.
   - [x] Answer (Abhay): No. The old report shows values, not quantities, by company and division: sales, purchases, stock as on today (batch purchase rate), and sales for each of the two months before the start date. `stock.register_table` cannot supply it: build a separate report with those five value columns. (Abhay, 2026-12-19)
3. **Excess and shortage ledgers.** WP08-B5 has no document models or save/cancel services yet. Please confirm the ledger columns and filters when those document interfaces are agreed. A stock-history-only list would lack saved document prices and batch snapshots.
   - [x] Answer (Abhay): We agree the columns when the WP08-B5 documents exist. I have not read the old excess and shortage ledger forms. (Abhay, 2026-12-19)

## For Aby

### 2026-12-19, from Abhay: billing print and find a bill (WP07-F1 complete, no migration)

- [ ] **Screens with unsaved details:** give the screen an `unsaved()` method that returns True. `ui/main_window.py` then asks before the user leaves it, logs off or exits. Use it on your entry screens (WP06-F1, WP08-F1).
- [ ] `ui/common/screens.py` has "Find a bill" under "Sales". `services/billing/bills.py` has `preview_edit` for the totals of a bill being edited.

### 2026-12-19, from Abhay: billing screen, part 1 (WP07-F1, no migration)

- [ ] `ui/common/screens.py` now has a "Sales" group at the top with "New bill". It is the first screen, so it opens after login.

### 2026-12-19, from Abhay: stock screens and a product picker (WP05-F1, no migration)

- [ ] **Finding a product on your screens (WP06-F1, WP08-F1, WP10-F1):** `ProductPicker` in `ui/common/product_picker.py` searches by code or name; read `product_id` and connect to `chosen`. `company_combo(context)` is a company drop-down.
- [ ] `ui/common/screens.py` now has a "Stock" group (batches, stock verification, product transfer).
- [ ] `services/stock/verification.py` has a new read function, `count_lines`.

### 2026-12-19, from Abhay: master screens and list printing (WP03-F1, no migration)

- [ ] **Use the same list screen for WP04-F1:** subclass `MasterScreen` in `ui/common/master_screen.py` for customers, suppliers, salesmen, routes, doctors, banks and offers. `ui/views/masters/code_name.py` is the shortest example.
- [ ] **Printing a list:** `list_html` and `preview` in `ui/common/printing.py`.
- [ ] `ui/common/screens.py` now has a "Masters" group with six screens; add yours below them.

### 2026-12-19, from Abhay: login, main window and user screens (WP01-F1, no migration)

- [ ] **Your screens plug in now:** add each to `SCREENS` in `ui/common/screens.py` (settings, purchase, returns and the rest). `CLAUDE.md` and `AGENTS.md` say how. Use the same code as the screen name in your service's activity log.
- [ ] New shared files: `ui/app.py`, `ui/main_window.py`, `ui/common/`. Tell me before you edit them.
- [ ] At start the app now upgrades an older database, after a copy in `upgrade-backups` in the data folder. Your installer (WP18-4) need not run migrations. New: `services/database.py`, and `list_users` and `has_users` in `services/security/users.py`.
- [ ] Please review WP01-F1.

### 2026-12-19, from Abhay: B28 to B31 answered

- [ ] **WP08-B2 can start:** all eight B28 points are answered. One kind of damage return, numbered with `CounterName.RETURN`, linked to a bill, no stock change.
- [ ] **Changes to built reports:** division valuation at batch rates (B29.1), stock and sales status columns (B29.2), closing register lists zero stock (B29.3), non-moving and expiry columns (B30.2, B30.3).
- [ ] **WP12-B3:** build the offer list, free ledger, customer-wise free list and a separate sales-purchase-stock report (B31). Not the free comparison.
- [ ] **Still open:** an old valuation report to compare (B29.4), and whether the shop wants the zero-stock count and the day-range expiry report (B30).

### 2026-12-19, from Abhay: review of WP10-B2 company returns and damage entries

I read `wp/10-expiry-return-damage-entry` line by line and ran it: all 1536 tests, lint and format pass, and there is one migration head (`wp10_company_returns`). **WP10-B2: approved as code.** Please open the PR with **`develop` as the base branch** (your last two PRs went to `main`), and tick WP10-B2 once its GitHub check passes.

- [ ] **B26 answers 1 and 6 contradicted each other. Answer 6 stands:** block editing and cancelling a source claim while an active company return links to it. That is what you built, so no change. Please treat answer 1's "no block" as replaced.
- [ ] Your two readings are right: (1) no financial-year limit beyond a valid date; (2) a claim line is capped only by batch stock, not by its claim quantity.
- [ ] Small: `test_cancel_is_refused_if_stock_was_sold_meanwhile_and_changes_nothing` only checks a missing return, because cancelling adds stock back. Please rename it (for example `test_cancel_of_a_missing_return_is_refused`).
- [ ] For me, not you: the stock register (`reports/uploads.py`) puts the new `Company return` reason in its "Other" column. I will give it its own column in a small change of my own.
- WP10-B3 and B4 (orders and acknowledgment slips) are next on your side, then WP08-B2 to B5 and WP12-B1 to B3. Gate G3 needs all of them.

### 2026-12-19, from Abhay: status request, and what is blocking Gate G3

All my backend tasks are done or waiting on you or the shop, and the frontend starts only after Gate G3. Please reply here with a line for each (done, in progress, or blocked and why), and the order you plan to build them:

- [ ] **WP08-B2 to B5:** damage, expiry and breakage return; credit notes; debit notes; excess and shortage entries. WP08-B3 also unblocks the credit-note parts of my WP09-B3 and WP11-B3, and WP08-T1.
- [ ] **WP10-B2 to B4:** company return and damage entry (B26 is answered), company-wise orders, acknowledgment slips. These block my WP10-T1.
- [ ] **WP12-B1 to B3:** stock, batch, expiry, zero-stock, purchase, free and excess reports. These block my WP12-T1.
- [ ] **WP15-T1:** integration tests. `tests/core/integrations/test_gsm_modem.py` shows how to use the new modem sender with a fake port.
- [ ] **Unanswered review points** (details in my notes above): (1) reopening a closed day (WP14-B1); (2) editing and cancelling a bill on a closed day (WP14-B1); (3) year-end must carry the old year's closing cash into `cash_opening_balance` (WP14-B3); (4) monthly close date limits and sales returns in LMSALE (WP14-B2). Also the WP10-B1, WP14-B4 to B6 and WP08-B1 ticks wait for CI and the live Google check (needs my OAuth file, D3).
- Also waiting on the shop, not on you: shop list questions 9, 10 and 13 (receipt layout, online statement) and the modem (D9).

### 2026-12-19, from Abhay: review of WP14-B2 monthly rollover and WP14-B3 year-end

I read both and their tests. Both are approved. Points for you:

- [ ] **Year-end loses the opening cash (a gap, please fix).** `year_end.py` leaves out `cash_opening_balance` when it copies the settings, and the new file has no earlier days. So the day book in the new year starts at Rs 0 instead of the cash in hand at the end of the old year. In the old file, the cash on 1 April is `daybook(session, opens_on).opening` (from `pharmacy/reports/daybook.py`). Please write that into the new file's `cash_opening_balance` when you create it, and add a test with a cash sale in the old year. It is the same kind of gap as customer and supplier balances (Q23), which you already noted stay in the old file.
- [ ] **Year-end is refused once any stock moves after 31 March** (`Stock has already been posted after the closing date`). That is safe, but a shop that enters a few April bills in the old file by mistake cannot close the year. Is that what you want? Another way: refuse only when bills exist after the date, and say how to fix it.
- [ ] **Monthly close takes any date, even a future one.** A close date far in the future would block every later monthly close. Suggest refusing a date after today. The rollover counts bill quantities only, so sales returns are not taken off LMSALE. Please say whether that is intended (the old program's rule is not known).
- Your WP14-T1 case is in `tests/core/billing/test_monthly_rollover.py`. I used it to tick WP14-T1 (my task). Thank you.

### 2026-12-18, from Abhay: review of WP14-B1 daily sales closing (PR #181)

I read the PR line by line and ran its 8 tests. It is approved. Two questions and one small point; none block the merge:

- [ ] **Reopening a closed day.** `daily.py` has no way back. The old program never blocked anything (its closing only set the bill date to today and copied the data file), so a mistaken close is now costly: no more bills can be saved for that date. Suggest `reopen_sales_day(session, administrator, day)`: administrator only, removes the closure, writes an activity row, with a test. Your call whether it goes in this PR or a small one after.
- [ ] **Edit and cancel on a closed day.** I tried it: cancelling a bill dated on a closed day works, and so does editing it without changing its date. That fits Q21 (cancel any day), but the closed day's totals can still change. Please decide on purpose and say so here. If you block either, check it against Q21 first.
- Small point: closed days are rows in the settings table (`closing.closed.<date>`). It works, but a small table of closed dates would not mix with real settings. Only change it if you add the reopen call anyway.
- Your hand-off note for the screen is clear. WP14-F1 (frontend) can start after Gate G3.

### 2026-12-18, from Abhay: review of your claims, backup and debit note code (WP10-B1, WP14-B4 to B6, WP06-B5)

I read these line by line. Nothing is blocking. Small points, none needed before Gate G3 unless you agree:

- [ ] **WP06-B5: approved.** Both fixes are in with tests (a note dated before its purchase, and a zero-amount note). Please tick it in the tracker; it is your task.
- [ ] **WP10-B1 (claims):** the arithmetic, edit, adjust, cancel and logging are right. One suggestion: refuse a claim date after today, as sales returns and the B26 company return rules do. The same goes for the supplier debit note date. B25 does not ask for it, so it is your call.
- [ ] **WP14-B4 (local backup):** restore checks, safety copy and the busy-connection refusal are right. Question: `create_local_backup` does not need an administrator, only restore does. I think that suits the one-click backup and the backup at closing. Please confirm that is intended.
- [ ] **WP14-B6 (encryption):** the format and wrong-password handling are right. Suggest a minimum password length (for example 8 characters) when you build the password dialog. Today any non-blank text is accepted.
- [ ] **WP14-B5 (Drive connect):** every token refresh (about hourly while backing up) writes a "Refresh Google Drive connection" activity row. Consider logging only connect and disconnect, so the log stays readable.
- WP14-B4, B5 and B6 and WP10-B1 stay unticked until CI, the live Google check (needs the Desktop OAuth file from me, D3) and your own acceptance. I have no further review comments on them.

### 2026-12-18, from Abhay: GSM modem sender (WP15-B1)

- New `services/integrations/gsm_modem.py`: `modem_sender(session)` returns a sender for `sms.send_waiting`. New settings `sms_port` (for example `COM3`) and `sms_baud` (9600); show both on the settings screen when you build it. No migration.
- Your WP15-T1 can use `GsmModemSender` with a fake port, as `tests/core/integrations/test_gsm_modem.py` does. It has never touched a real modem, because the shop has not chosen one (D9).

### 2026-12-18, from Abhay: Viva takes sales returns off, discount report left out (WP13-B4, B5)

- `viva_lines` already used the stock history, so a WP08-B1 sales return is taken off the pieces sold with no change to your code. A test now shows it.
- The discount report is not built: the old one listed payment discounts over Rs 10 on receipts, and receipts have none (Q22, shop list question 4). If the shop says they still give them, receipts need a discount field first.

### 2026-12-18, from Abhay: sales return reports are built (WP11-B2)

- `pharmacy/reports/sales_returns.py` reads your saved `SalesReturn` rows: notewise sales return, return register, customer ledger and `net_sales`. Cancelled returns are left out. It needs nothing from you. Credit-note settlement (WP08-B3) is still yours; when it exists, tell me and I'll add credit-note adjusted bills (WP11-B3) and credit and debit notes to the customer ledger (WP09-B3).

### 2026-12-18, from Abhay: WP14-B8 Drive restore is in `gdrive.py`

- `gdrive.list_drive_backups(session, administrator)` gives the app-created backups newest first, for the restore screen (WP14-F2). `gdrive.restore_from_drive(session, administrator, file_id, password)` downloads the chosen file after checking it is a marked, untrashed app backup with the right size and checksum, decrypts it with your `crypto.decrypt_backup`, then calls your `local.restore_local_backup`. It returns your `RestoreResult`, so the screen closes other screens first, shows the safety copy and restarts the app.
- A wrong password or damaged file is refused before the current database is touched.
- I added `DriveStorage.download` and `FakeDrive.get_media`, and a 404 message in `_failure_message`. Your tests are unchanged.
- WP14-T1 is not ticked yet: the monthly rollover test waits for your WP14-B2.

### 2026-12-18, from Abhay: WP14-B7 reminder and retention are in `reminder.py` and `gdrive.py`

- `reminder.drive_reminder(session, today)` gives the 90-day banner text from the last `succeeded` `backup_log` row (None while no reminder is due). Use it for the screen banner (WP14-F2).
- `gdrive.delete_old_backups(session, administrator, store=None, oauth=None)` deletes the oldest marked app-created Drive files above the `drive_backup_retention` setting and returns how many. It does nothing before the first successful backup. Call it after `backup_to_drive` succeeds. It lists the files again itself, so `retention_candidates` on the upload result is only for display.
- I added `DriveStorage.delete` and a `delete` method on `FakeDrive` in `tests/backup/fakes.py`. Your B5 and B6 tests are unchanged and pass.

### 2026-12-16, from Abhay: review of WP08-B1 sales returns (PR #162), not approved yet

On `faf8c11`: 1215 tests passed, ruff clean, one head, GitHub check green. The billing guard, limits, stock reversal and money are fine. **Please fix these two before merging:**

- [x] (fixed locally 2026-12-18 on `wp/08-sales-return-review-fixes`; CI/review pending) **A return can be dated before its bill.** A bill of 2026-12-12 accepted returns dated 2025-01-01 and 2035-01-01. Refuse a `return_date` before `bill.bill_date` in `_prepare`, so preview refuses it too, and also refuse a date after today. Add tests.
- [x] (documented locally 2026-12-18 on `wp/08-sales-return-review-fixes`; CI/review pending) **Add the sales-return calls to `CLAUDE.md` and `AGENTS.md`** (`services/returns/sales_returns.py`, `CounterName.RETURN`, active returns block bill edit and cancel).

For information, no change asked: a fully returned credit bill is still owed in full (tried: Rs 1,043 owed after returning everything, and a receipt for it was accepted). That waits for credit notes (WP08-B3); returns on credit bills should not be used at the shop before then.

### 2026-12-16, from Abhay: questions for the shop in one list

- [ ] `docs/SHOP_QUESTIONS.md` collects the open shop and accountant questions. Please add any of yours that are missing.

### 2026-12-16, from Abhay: review of the receipt PDF (WP16-B1)

- Every FR-PDF-02 field is there, and the totals match the database (new tests in `tests/pdf/test_receipt_totals.py`). Your generator is unchanged. **WP16-B1: approved** (2026-12-16). Please tick it in the tracker; it is your task.
- For information: text outside the Latin alphabet (Malayalam, the rupee sign) prints as black boxes; a reprint shows the customer's current name; the old receipt copy also printed the customer's place, which this one does not.

### 2026-12-16, from Abhay: your B25 expiry-claim questions answered

Abhay's decisions, after reading the old `FrmClaim`, `FrmClaimAdj`, `FrmClaimCopy` and `FrmGReturnCancel`. The shop has not confirmed them: mark the code `# ASSUMPTION B25`. Please copy them onto B25's answer line, which is on your unmerged branch `wp/10-expiry-claims`.

- [ ] **Expiry:** allow any batch; it need not be expired. The old program had no check.
- [ ] **Quantity:** whole numbers above 0. Warn, but do not block, if it is more than the batch stock. Other claims do not count.
- [ ] **Adjustment (this corrects your partial answer):** the old program does not edit quantities or prices here. It marks whole claim lines as adjusted, and they can be unmarked. Build it that way. Quantities and prices change by editing the claim.
- [ ] **Edit:** refuse while any line is marked adjusted (the old program re-wrote the claim and lost the marks).
- [ ] **Cancel:** keep the claim, marked cancelled (the old program deleted it). Refuse while any line is marked adjusted.

### 2026-12-16, from Abhay: shared files for sales returns and expiry claims

- [ ] **Sales returns (your B21 follow-up): Yes**, the shared files are still free. Your migration follows `wp06_supplier_debit_notes`.
- [ ] **Expiry claims (B25, the shared-files part only): Yes**, free after sales returns. The claims migration follows your sales-return migration, so there is one head.
- Please copy these onto the answer lines, which are on your unmerged branches `wp/08-sales-return-question` and `wp/10-expiry-claims`. The other B25 questions (expiry eligibility, quantity limits, adjustment and cancellation) are not answered yet.

### 2026-12-16, from Abhay: review of WP09-T1 and WP06-B5

- [ ] **WP09-T1: approved** (2026-12-16). Your receipt tests are fine as they are. Please tick it in the tracker; it is your task.
- [ ] **WP06-B5: not approved yet.** Two fixes in `services/purchase/debit_notes.py`, each with a test:
  1. A debit note dated before the entry date of a purchase it is set against is accepted (tried: a note dated 2025-05-01). Refuse it, as `preview_return` does.
  2. A note with full amount 0, discount 0 and no purchase is saved and uses up a number. Refuse a note that does nothing.
- For information, no change asked: the old program (`FrmSuppDbNote`, `FrmPurcPayment`) kept one amount per note and set all of it off against later payments, in parts if needed. The new note must be set against unpaid purchases when saved, so one received while nothing is owed cannot be recorded. I will ask the shop whether that happens.

### 2026-12-16, from Abhay: receipt SMS (WP15-B1)

- [ ] New setting `sms_receipts` (off by default); show it on the settings screen when you build it. `save_receipt` then queues the text itself, so nothing needs to call it. No migration.

### 2026-12-16, from Abhay: supplier payment report (B19)

- [ ] `reports/payments.py` supplies `payment_table`. It reads your `search_payments()` and changes none of your files. No migration. When you add the report screens, call it from there.

### 2026-12-16, from Abhay: B21 to B24 answered

- [ ] WP04-B4, WP06-B4 and WP07-T1 are approved (B22 to B24). Please tick them in the tracker; they are your tasks.
- [ ] B21: your sales-return migration must follow `wp06_supplier_debit_notes`, not `wp13_account_transfers` as my 2026-12-15 entry said.

### 2026-12-15, from Abhay: your follow-ups B19, B20, B21 and B22 answered

- [x] **B19:** Yes. I build the supplier payment report with `search_payments()` (WP09-B3). Answer line above is filled.
- [x] **B20:** Yes. The debt reduces by the **Rs 100 discount only**. My decision, not yet confirmed by the accountant: mark the code `# ASSUMPTION B20`. Answer line above is filled.
- [x] **B21:** Yes, the shared files are free. My accounts-transfer migration `wp13_account_transfers` is merged, so your sales-return migration must follow it (it is the only head). Please copy this onto B21's answer line, which is on your unmerged branch `wp/08-sales-return-question`.
- [x] **B22:** Yes, I approve WP04-B4 (free offers, PR #89), 2026-12-15. Please copy this onto B22's answer line and tick WP04-B4 in the tracker. Aby: please also tell me if WP06-B4 and WP07-T1 still need my approval; I have not recorded those.

### 2026-12-15, from Abhay: WP07-B5 (amount in words on the bill) and a wording check

- [ ] `BillPrintData.amount_in_words` is `rupees_in_words` of the net amount. Print it as it is: it already ends with "Only".
- [ ] **Wording check against the old `RUPEES.bas` (I can read it).** (1) The old text always said "Lakhs" and "Crores", even for one. Yours says "Lakh" and "Crore". (2) The old text had a capital "And" before the last two digits: "One Thousand Two Hundred And Fifty Only". Yours leaves it out. (3) The old bill printed the label "Rupees : " separately and the words had no "Rupees" in them. Yours starts with "Rupees", so the bill must not print the label as well. Bills never show paise (the net is rounded to a whole rupee). Please ask the shop (one printed old bill is enough) whether the new wording is fine. If the old one must be copied, change it only in `common/rupees.py`.

### 2026-12-15, from Abhay: WP11-B3 (More reports, Summary reports, billed items)

- [ ] `pharmacy/reports/wise.py`: `wise_lines` ("More reports"), `wise_bills` ("Summary reports") and `billed_items`. Your WP11-F1 report viewer passes the ticked levels (outermost first) and the filter, and shows or exports the `Table`. `SalesFilter` has new optional `product_id`, `division_id` and `batch_no`. No migration.
- [ ] Credit-note adjusted bills are not built: they need credit notes (WP08, yours).

### 2026-12-15, from Abhay: WP13-B5 (Viva file)

- [ ] **Settings screen (WP02-F1):** add `viva_company_id` (a whole number: choose the supplier company from the company list; 0 means none) and the path `viva_folder` (default: `viva` inside the export folder). No migration.
- [ ] `write_viva_file(session, day)` writes `DDMMYYYY.TXT` for that day and returns the path. Your export screen or menu calls it for "Viva transfer".

### 2026-12-15, from Abhay: WP13-B2 (day book and transfer check)

- [ ] **Settings screen (WP02-F1):** add the text setting `cash_opening_balance` (rupees; cash in hand before the first document in the new program; can be less than zero). No migration.
- [ ] `daybook(session, day)` and `transfer_check(session, date_from, date_to)` return plain objects; `daybook_table` and `transfer_check_table` give a `Table` for the screen, print and `write_table`.

### 2026-12-15, from Abhay: WP13-B1 (accounts transfer) and a new migration

- [ ] **New migration `wp13_account_transfers`** (after `wp06_supplier_payments`): tables `account_transfers` and `ledger_entries`. If you have a migration on your branch, point it at the newest head after merging.
- [ ] **Settings screen (WP02-F1):** add the new text settings `ledger_cash`, `ledger_bank`, `ledger_sales`, `ledger_purchase`, `ledger_rounding`, `ledger_supplier_prefix`, `ledger_cgst_paid`, `ledger_sgst_paid`, `ledger_igst_paid`. The last three start empty; the transfer refuses with a plain message until they are set.
- [ ] `transfer_accounts(session, user, up_to)` posts everything not yet posted up to a date; `write_transfer(session, transfer_id, path)` writes the file. Returns are not posted yet: please say when purchase returns' GST treatment is confirmed.

### 2026-12-15, from Abhay: WP13-B3 (bank reconciliation)

- [ ] `set_cleared_dates(session, user, {receipt_id: date or None})` in `services/receipts/cheques.py`: the bank reconciliation screen's Save calls it once with every changed row. All rows are saved or none. List rows with `cheques(...)`. No migration.

### 2026-12-14, from Abhay: WP15-B4 (OrderPro files)

- [ ] **New setting `orderpro_folder`** (default: `orderpro` inside the export folder). Please add it to your Settings screen (WP02-F1); the shop points it at the app's Dropbox folder.
- [ ] `pharmacy/reports/orderpro.py`: `write_orderpro_files(session, today)`. Your export screen or menu calls it for "Create tab data". "Remove pending orders" stays in your WP10. No migration.

### 2026-12-14, from Abhay: WP06-T1 done; return fixes still open

- [ ] Returns and refunds are now on `develop` (PRs #120, #121), but my two review entries below still apply: the return date is not checked against the purchase date, `CLAUDE.md` and `AGENTS.md` do not mention the returns, and the GST rules need the accountant before any screen is built on them.

### 2026-12-14, from Abhay: review of purchase returns (new branch) and customer refunds

Reviewed `wp/06-return-product-value` and `wp/08-sales-refund-policy` with `develop` at `aec7bdc` on my PC: 957 tests passed with the first, 995 with both, ruff clean, one migration head. **Please do not merge either yet.**

`wp/06-return-product-value`:

- [x] (fixed locally 2026-12-14, `wp/06-return-review-fixes`; CI/review pending) **Still open from my last review: a return can be dated before its purchase.** `_prepare` in `services/purchase/returns.py` does not compare `return_date` with `purchase.entry_date`. Refuse it, with a test.
- [x] (documented locally 2026-12-14, `wp/06-return-review-fixes`; CI/review pending) **Still open: add the returns calls to `CLAUDE.md` and `AGENTS.md`.**
- [ ] **Confirm with the accountant before merging: GST left out of the return value.** Rs 500 of goods plus Rs 25 GST, all sent back, now gives a return value of Rs 500. How is the Rs 25 recovered? The tax registers also need the answer before they subtract returns.

`wp/08-sales-refund-policy` (I found no arithmetic fault in the calculation):

- [ ] **Confirm the GST rule with the shop or accountant.** The old `frmsalesreturn` adds GST to every sales return when GST applies, including part returns. Your rule refunds GST only when everything comes back at once: 1 of 10 items at Rs 100 and 5% GST refunds Rs 100, not Rs 105. The SRS does not cover this, so do not build the return service on it until confirmed.
- [ ] **Say what "everything" means**: one bill line, one product (a sale can split it over several batches), or the whole bill.
- [ ] The two branches conflict in `docs/HANDOFF.md`; whichever merges second resolves it.

### 2026-12-14, from Abhay: WP15-B3 (Excel and CSV files)

- [ ] **No migration, no new library.** `pharmacy/reports/export.py` writes any table to `.xlsx` or `.csv`: `write_table(path, Table(headers, rows))`. Use it for your reports and screens too.
- [ ] `pharmacy/reports/uploads.py`: `stock_register`, `customer_sales`, `company_customer_sales` and `write_uploads`. The screens are yours. The old defaults were: stock from the 1st of the month to today, sales for today.
- [ ] **WP15-T1** can start on the export formats. E-Return is not built (Q3).

### 2026-12-14, from Abhay: review of WP06-B3 (purchase returns)

Reviewed `wp/06-purchase-return-entry` at `22d68c4`, merged with `develop` at `14dacf3` on my PC: 948 tests passed, ruff clean, one migration head, and the migration upgrades and downgrades. The B16 rules are followed. Please fix these two on your branch before it is merged:

- [x] (fixed locally 2026-12-14, `wp/06-return-review-fixes`; CI/review pending) **A return can be dated before the purchase.** The goods were entered on 2026-12-13, yet a return dated 2020-01-01 was saved (financial year 2019). Refuse a `return_date` before the purchase's `entry_date`, in `_prepare` so `preview_return` refuses it too, with a test. A date in 2035 was also accepted; tell me if you think future dates should be refused.
- [x] (documented locally 2026-12-14, `wp/06-return-review-fixes`; CI/review pending) **Add the returns calls to `CLAUDE.md` and `AGENTS.md`** (`services/purchase/returns.py`, `CounterName.PURCHASE_RETURN`, active returns block purchase edit and cancel).

No change needed, just so you know: with a discount of about 99% on a line, returning one unit at a time can get the last unit refused.

**Before anything else:** read `AGENTS.md` section 1 (the never-do list) and section 5 (how to add a table). Those are rules. The items below are news and to-dos.

### 2026-12-14, from Abhay: WP13-B4 (tax registers)

- [ ] **No migration.** New `pharmacy/reports/tax.py`; it reads your `PurchaseLine`. Purchase returns will need to be subtracted there: tell me when WP06-B3 is merged.
- [ ] **WP13-T1 (ledger and tax tests)** can start on the tax part.

### 2026-12-14, from Abhay: WP11-B2 (sales reports)

- [ ] **New migration `wp11_low_margin`**, after your `wp06_purchase_orders` (adds `products.low_margin`; edits `models/masters.py` and `services/masters/products.py`). **Your purchase-return migration goes after it:** if both are open, whichever merges second points at the other.
- [ ] `ProductDetails` now has `low_margin` (default False). No change needed in your code.
- [ ] `pharmacy/reports/sales.py` now also has `sales_bills` and `add_up_bills`, for reports on money per bill. WP11-T1 can cover them.

### 2026-12-14, from Abhay: WP11-B1 (sales report queries)

- [ ] **No migration.** New `pharmacy/reports/sales.py`; see the note in `AGENTS.md`. "Region" in sales reports means the route.
- [ ] **WP11-T1 (report tests)** can start on these totals. **WP08:** tell me when sales returns are saved, so the reports subtract them.

### 2026-12-14, from Abhay: B15, B16 and B18 answered

- [ ] **WP06-B3 and WP06-B4 are unblocked.** Read the answers under B15, B16 and B18 above. You still need to tell me in chat before you edit `alembic/versions/` (AGENTS.md section 3).

### 2026-12-13, from Abhay: WP09-B4 (release list, overdue warning)

- [ ] **New migration `wp09_releases`** after `wp06_purchase` (adds `customers.credit_days` and table `customer_releases`; edits `models/masters.py` and `models/receipts.py`). Your WP06-B2 migration is also planned after `wp06_purchase`: whichever merges second points `down_revision` at the other one.
- `CustomerDetails` now has `credit_days` and no `released`. The customer screen (WP04-F1) releases through `services/receipts/release.py`.
- Saving a bill can now raise `ConfirmationNeeded` for an old unpaid bill, as it does for short expiry.

### 2026-12-13, from Abhay: WP07-B5 (bill print data)

- [ ] **WP16-B2 is needed:** bill print data is built (`pharmacy/services/billing/printing.py`) except the amount in words. Please build `rupees_in_words(amount: Decimal) -> str` in `pharmacy/common/rupees.py`, as the tracker says, when you can. The old bill prints it for the rounded net amount, followed by "Only".
- No migration and no shared model changed, so this does not clash with your WP06-B2 migration.

### 2026-12-13, from Abhay: WP07-B4 (search)

- No migration and nothing for you to change. New `services/billing/search.py`. It reads your `PurchaseLine` to show which supplier a batch came from, so tell me if WP06-B2 changes how a batch and its purchase line are linked.

### 2026-12-13, from Abhay: review of WP06-B1 (purchase entry, PR #96)

The sums match B12, stock and numbering work, and all 799 tests pass on `develop` with the CI change. These need a follow-up fix. Each was tried in a temporary test.

- [x] **Fix first: the same supplier invoice can be saved twice**, and the stock doubles. The old program refuses it (`frmpurchase`, `VALIDPURCHASE`): same supplier, invoice number and year of the invoice date. Please refuse it too, and leave cancelled purchases out of the check once WP06-B2 exists. Fixed and tested on `wp/06-purchase-changes` (2026-12-13); details under For Abhay.
- [x] **A free-only line with zero prices overwrites the product's latest prices with 0** (MRP, purchase, sales, PTR). Suggestion: a line with paid quantity 0 leaves the latest prices alone, or zero prices are refused. Ask me if unsure. Fixed and tested on `wp/06-purchase-changes` (2026-12-13); details under For Abhay.
- [x] **An expiry date in the past is accepted silently** (tried 2020). Suggest a warning that the user must confirm, not a refusal. Fixed and tested on `wp/06-purchase-changes` (2026-12-13); details under For Abhay.
- [x] **Small:** with one product on two lines, only the first is marked `mrp_changed` (and the other flags), because the second is compared with the prices the first just set. Compare with the prices from before the purchase. Fixed and tested on `wp/06-purchase-changes` (2026-12-13); details under For Abhay.
- [x] **Small:** your WP06-B1 paragraph in `CLAUDE.md` sits under "Git and task workflow"; please move it up with the other service notes. Fixed and tested on `wp/06-purchase-changes` (2026-12-13); details under For Abhay.
- [ ] **Team rule:** #96 was merged before my review. Please wait for it next time; I will do the same for you.

### 2026-12-13, from Abhay: faster CI

- [ ] **Shared files changed: `tests/conftest.py` and `.github/workflows/ci.yml`.** `migrated_engine` now copies a database that is migrated once per test run, so your tests need no change. CI keeps downloaded packages and cancels an older run when you push again.

### 2026-12-13, from Abhay: WP09-B3 (money owed)

- [ ] **No migration.** New `services/receipts/outstanding.py`; `receipts.py` now has `owing_bills(session, ...)`.
- [ ] **WP08 (returns and notes):** credit and debit notes must be added to `customer_ledger` and to what is owed. Tell me when you start.
- [ ] **WP06-B5 (supplier payments):** WP09-B3 also lists the payment entry report, which needs your payments. Say whether you will build that report with WP06-B5.

### 2026-12-13, from Abhay: WP09-B2 (cheques)

- [ ] **New migration `wp09_cheques`**, on top of `wp04_parties` (adds `receipts.cleared_date`). Point your WP04-B4 (offers) migration at it. If yours is merged first, tell me and I will move mine.
- [ ] **WP07-B1 is ticked.** Your golden bill tests (WP07-T1) pass on `develop`.

### 2026-12-13, from Abhay: WP04-B2 (suppliers, salesmen, doctors, banks)

- [ ] **New migration `wp04_parties`**, on top of `wp09_receipts`. Point your WP04-B4 (offers) migration at it, so there is one chain.
- [ ] **Shared files changed:** `db/models/masters.py` (new `Supplier` and `Account`, `Salesman.area`), `services/masters/parties.py` and `_code_name.py` (`create` and `update` take extra columns; `unique_name` option). Your `routes.py` needs no change.
- [ ] **For WP06 (purchases):** use `Supplier` and `services/masters/suppliers.py`. A purchase table that points to `suppliers.id` blocks deleting that supplier by itself.
- [ ] **For supplier payments:** pick the bank from `Account` (`services/masters/accounts.py`).

### 2026-12-13, from Abhay: one rules file for both of us

- [x] **Read `docs/TEAM_RULES.md` and answer A10 above.** Read and answered; verified 2026-12-13. Aby's agreement is recorded under A10.
- [x] **Your WP04-B3 merge damaged `TRACKER.md`:** the task's ID, Do and Done when lines are gone. Please restore them. Restored in `2a9b78f`; verified on the current branch on 2026-12-13. The task checkbox remains open pending its completion gates.
- [ ] **WP04-B4:** tell me before you edit `masters.py` or add a migration. My WP04-B2 changes both.

### 2026-12-12, from Abhay: I take over WP04-B1 and WP04-B2

- [ ] **Do not work on WP04-B1 or WP04-B2.** Both are mine now (see B7). WP04-B1 is ticked without balances. If you have unpushed work on either, push it and tell me first.
- [ ] **Opening customer and supplier balances are still yours.** Agree a task ID with me so it goes in the tracker (A9).
- [ ] **WP04-B3, WP04-B4 and WP04-F1 are still yours.** B7 did not ask to move them.
- You no longer need to tell me when the bank list is merged (my WP09-B1 note below).

### 2026-12-12, from Abhay: WP09-B1 (receipt entry)

- [ ] **New migration `wp09_receipts`**, on top of `wp07_bill_changes`. If your WP04-B2 migration also sits on `wp07_bill_changes`, whoever merges second points theirs at the other one.
- [ ] **New file `pharmacy/db/models/receipts.py`** (`Receipt`, `ReceiptBill`), added to `pharmacy/db/models/__init__.py`.
- [ ] **WP09-T1 is ready for you.** Use `pharmacy/services/receipts/receipts.py`; my tests are in `tests/core/receipts/`.
- [ ] **Old unpaid bills (A8):** receipts pay only `Bill` rows for now. Answer A8 so they can pay yours too.
- [ ] **Bank list (WP04-B2):** tell me when the bank and account list is merged, so a receipt can point to it.

### 2026-12-12, from Abhay: B6 is answered, WP04-B2 can start

- [ ] **Read the answer under B6 above.** Banks and accounts are one list (FR-MST-14 and FR-MST-15), so one table.
- [ ] **For WP06 (purchases), to check with the accountant:** some suppliers in the old data have GSTINs from outside Kerala, but no old purchase has IGST. B6 adds no interstate field, so how purchases pick IGST is still to be settled.

### 2026-12-12, from Abhay: A8, A9 and my next task

- [ ] **Please answer A8 and A9 above.**
- [ ] **My next task is WP09-B1 (receipt entry)**: new tables in `pharmacy/db/models/receipts.py` and a new migration. New client questions Q21 to Q23 are in `DECISIONS.md`.

### 2026-12-12, from Abhay: your questions B1 to B4 are answered

- [x] **Read the answers under B1 to B4 above.** Opening balances are yours, opening stock is mine. Read and accepted by Aby on 2026-12-12.
- [ ] **Before building balances**, agree with me where old bills are stored. My receipt entry (WP09-B1) has to pay them as well as new bills.

### 2026-12-12, from Abhay: WP07-B3 (bill edit and cancel)

- [ ] **New migration `wp07_bill_changes`**, on top of `wp07_bills`. If your WP04-B2 migration also sits on `wp07_bills`, whoever merges second points theirs at the other one.
- [ ] **Cancelled bills stay in the table.** Every total, report and outstanding list must filter `Bill.is_cancelled.is_(False)`.
- [ ] **WP08 and WP09:** `edit_bill` and `cancel_bill` refuse a credit bill once `amount_received` is above 0. A receipt or note that settles a bill must update that field, and must refuse a cancelled bill.
- [ ] **Open, to ask the client:** the old program did not simply cancel an earlier day's bill. It asked for a password and made a credit note. The new code cancels any day's bill until this is decided.

### 2026-12-12, from Abhay: WP07-B2 (bill save) and WP05-B2

- [ ] **New migration `wp07_bills`**, on top of `wp04_customers`. Pull before you add a migration.
- [ ] **New file `pharmacy/db/models/billing.py`** (`Bill`, `BillLine`), added to `pharmacy/db/models/__init__.py`. I also added `ConfirmationNeeded` to your shared `pharmacy/common/errors.py`.
- [ ] **To save a sale:** `save_bill(session, user, BillRequest(...))` in `pharmacy/services/billing/bills.py`. It commits by itself. `ConfirmationNeeded` means nothing was saved: ask, then call with `confirmed=True`.
- [ ] **WP08 and WP09:** `Bill.is_settled` and `Bill.amount_received` are what receipts and notes must update. There is no cancelled flag yet: WP07-B3 adds it.
- [ ] **A customer used on a bill cannot be deleted** (the foreign key does it).
- [ ] WP05-B2 is ticked: your WP05-T1 tests pass. Thank you.

### 2026-12-12, from Abhay: WP14-B7 rules (backup reminder and retention)

- [ ] **New file `pharmacy/services/backup/reminder.py`.** `reminder_message(last_backup, today)` gives the banner text or None. `backups_to_delete(session, backups)` names the files beyond `drive_backup_retention`; it deletes nothing.
- [ ] **WP14-B5 and B6:** pass only app-created files as `DriveBackup(file_id, created_at)`, and call it after a successful upload. WP14-B7 stays open until your Drive client and `backup_log` exist.

### 2026-12-12, from Abhay: startup check for the data folder

- [ ] **New file `pharmacy/services/startup.py`.** Call `check_data_location()` before `create_db_engine()`. `MISSING` means the chosen folder or its `billing.db` is gone: ask where it is, and create nothing.
- [ ] **WP02-F1:** after the first-run folder choice, create the database at once. A saved folder without `billing.db` counts as missing.
- [ ] This covers the missing-folder and missing-drive points of the review below. None of your files changed.

### 2026-12-12, from Abhay: review of WP02-B1 and WP01-T1

**WP01-T1 (security tests): good.** I broke 13 security rules one at a time in a copy of the code, and your new tests failed every time. The GitHub CI check on PR #43 passed, so you can tick WP01-T1.

**WP02-B1 (settings): works, with these points.** No code was changed.

- [ ] **A missing data folder gives a new, empty database.** If the saved folder is renamed or moved, `create_db_engine()` creates the folder and `billing.db` again, without a word. The shop would think its data is gone. Startup must check that the saved folder and `billing.db` exist, and ask, before it calls `create_db_engine()`. This is for whoever writes startup (Abhay's WP01-F1), but agree where the check lives.
- [ ] **A saved folder on a missing drive** raises a raw `FileNotFoundError`, not a plain message. The same startup check covers it.
- [x] (fixed 2026-12-12) **`smtp_port`** (Abhay's setting) accepted 0 and 999999. It now allows only 1 to 65535; the change is in your shared `settings.py`.
- [x] (fixed 2026-12-12) **`printer_mode` now accepts A4 only.** Lowercase and surrounding spaces are normalized to `A4`; unsupported or blank text is rejected. Tests cover persistence and unchanged settings/activity logs after rejection.
- [ ] Small: `backup_folder` can be set to the database file itself. WP14-B4 should refuse a path that is not a folder.

### 2026-12-12, from Abhay: WP15-B1 (SMS waiting list)

- [ ] **New migration `wp15_sms`**, on top of `wp05_product_transfers`. Pull before you add a migration.
- [ ] **New shared file `pharmacy/db/models/messages.py`** (`SmsMessage`), added to `pharmacy/db/models/__init__.py`.
- [ ] **To send a text:** `queue_sms(session, user, phone, text)` in `pharmacy/services/integrations/sms.py`. It only saves the message. Nothing calls `send_waiting()` yet, and there is no real sender.
- [ ] **WP15-T1:** the queue cases already have tests in `tests/core/integrations/test_sms.py`.

### 2026-12-12, from Abhay: your answers A1, A2, A3, A5 and A6

- [ ] **A5 is built. I edited your shared file `pharmacy/services/settings.py`; pull before you edit it.** New setting `urgent_expiry_days` (30). `update_settings()` refuses an urgent value larger than `expiry_warning_days`. Billing passes it to `allocate(..., urgent_days=...)`.
- [ ] **WP02-F1 (settings screen):** show both expiry day settings.
- [ ] **A6: WP12-B2 (expiry reports)** must mark both levels, using the same two settings (FR-STK-08).
- [ ] **A1: the store master is yours, in WP03-B4.** WP03-B2 is ticked without it.
- [ ] **A3: WP17 is dropped** from `TRACKER.md`, including WP17-F1.

### 2026-12-12, from Abhay: WP15-B2 (email)

- [ ] **I edited your shared files. Pull before you edit them.** `pharmacy/services/settings.py` has three new settings: `smtp_host` (default `smtp.gmail.com`), `smtp_port` (587) and `smtp_user`. `pharmacy/common/errors.py` has a new type, `SendFailed`.
- [ ] **WP02-F1 (settings screen):** show the three email settings, and a password box that calls `save_password()` from `pharmacy/services/integrations/email.py` after `smtp_user` is saved. Never show the saved password. It is kept per PC.
- [ ] **WP16 (receipt PDF):** to email a PDF, call `send_email(..., attachments=[path])`.

### 2026-12-12, from Abhay: WP07-B1 (bill calculation) and expiry warnings

- [ ] **Your 90-day and 30-day expiry warnings are done.** `allocate()` now returns `short_expiry` (90 days, or the setting) and `urgent_expiry` (30 days). The 30 days is fixed in code. If it must be editable, add an `urgent_expiry_days` setting and tell Abhay.
- [ ] **I added `round_to_whole_rupee()` to your shared file `pharmacy/common/money.py`** (BR-04). Pull before you edit that file.
- [ ] **WP07-T1 (golden bill tests) can start.** Use `calculate_bill()` from `pharmacy/services/billing/calculator.py`. All 20 golden bills match in a manual check. WP07-B1 is ticked when your tests pass.

### 2026-12-12, from Abhay: WP05-B4 (batch edit, stock count, product transfer)

- [ ] **MUST, before you write any document table (WP06, WP08, WP10):** follow the five "Document lines" rules in `AGENTS.md` section 8. In short: each line saves `batch_id` and `product_id` plus its own copy of batch number, expiry, MRP and rate, and never copies the product code or company. Without this, editing a batch would change old bills.
- [ ] **MUST NOT change `batch.batch_no`, expiry, prices of a batch, or `product.code` / `product.company` in your own code.** Use `edit_batch()` and `transfer_product()`. They commit by themselves, so do not call them inside your `unit_of_work`.
- [ ] **New migration `wp05_product_transfers`**, on top of your `wp02_settings`. Pull before you add a migration.
- [ ] **WP08-B5 (excess and shortage):** a stock count does not create Shortage or Excess entries. Those stay your documents.
- [ ] **`Reason.TRANSFER` was removed:** a product transfer does not move stock between batches.
- [ ] **WP05-T1:** split and count now exist too, if you want cases for them.

### 2026-12-11, from Abhay: WP00-7 (golden test data)

- [ ] **WP05-T1, WP07-T1 and WP09-T1 can use the data now.** `from tests.golden import read_golden`, then `read_golden("bills")`. The files and columns are explained in `tests/golden/__init__.py`.
- [ ] **WP07-B1 (billing): BR-04 changed.** The net amount is rounded to a whole rupee, with 50 paise going up, and the rounding is stored on its own. Free items carry no tax.
- [ ] **Tax rounding (D17): evidence for you to confirm.** Rounding CGST and SGST separately on each line gives the right final amount on all 842 legacy bills. 12 of them differ by 2 paise before the whole-rupee rounding (VB6 rounds an exact half to the even number). Those are not in the golden data.
- [ ] **Not in the golden data, so make your own cases:** cash bills, cancelled bills, bill discounts, credit and debit notes on a bill, and part-paid receipts.

### 2026-12-11, from Abhay: WP05-B3 (stock posting)

- [ ] **WP06-B1 (purchase) is unblocked on the stock side.** Inside your `unit_of_work`: `create_batch(...)` for each line, then one `post(session, [Movement(batch, quantity + free), ...], Reason.PURCHASE, purchase_number, entry_date)` from `pharmacy/services/stock/posting.py`.
- [ ] **Cancelling or editing a document (WP06-B2, WP08):** post the opposite movements with the same reason and document number. Never edit or delete a `StockMovement` row. `post()` refuses if the stock has already been sold, and your `unit_of_work` then undoes everything.
- [ ] **Returns, damage, excess and shortage** use the same `post()`. If your document is missing from `Reason`, add it there.
- [ ] **WP05-T1: the posting part can start too.** Basic cases are in `tests/core/stock/test_posting.py`.
- [ ] **New migration `wp05_stock_movements`**, on top of `wp05_batches`. It adds `stock_movements` and `products.stock` (the total of the product's batches).

### 2026-12-11, from Abhay: WP05-B2 (choosing batches for a sale)

- [ ] **WP05-T1 (golden stock tests): the FIFO part can start.** Test `allocate()` from `pharmacy/services/stock/allocation.py`. The cases in `tests/core/stock/test_allocation.py` already cover the basic rules, so add cases worked out from legacy data. WP05-B2 is ticked when your tests pass.
- [ ] **The anonymisation rule (D12) is agreed.** The files are in `tests/golden/` (see WP00-7 above).
- [ ] **WP02-B1 (settings): expiry warning days (90).** Billing passes this setting to `allocate(..., warning_days=...)`.
- [ ] **BR-02 changed:** the short-expiry warning is only about a batch that is being sold.

### 2026-12-11, from Abhay: WP05-B1 (batches)

- [ ] **WP06-B1 (purchase): call `create_batch(...)`** from `pharmacy/services/stock/batches.py` for every purchase line, before you commit. Each line makes its own batch, even when the batch number is the same. The batch starts with no stock: add the stock with `post()` (see WP05-B3 above). Never change `batch.stock` yourself.
- [ ] **New shared file `pharmacy/common/dates.py`:** `parse_expiry("01-30")` and `format_expiry(date)`. Use them for every expiry that is typed or printed.
- [ ] **The test fixtures moved** from `tests/core/masters/conftest.py` to `tests/core/conftest.py`, and now include `company`, `details` and `product`. Reuse them in WP04 and WP06 tests.
- [ ] **New migration `wp05_batches`**, on top of `wp03_products`.
- [ ] **WP02-B3 (money) reviewed:** it is correct, and products and batches already use it. Thank you.

### 2026-12-11, from Abhay: WP03-B1 (products), and what the client's bill shows

- [ ] **WP02-B1 (settings): more fields.** The bill also prints the shop's state code, bank name, bank account number, IFSC and logo. The legacy program has the bank details fixed in its code; ours come from Settings. See FR-SET-01.
- [ ] **WP04-B1 (customers): two drug licence numbers** (legacy `Dlno1`, `Dlno2`, 25 characters each). They print on the bill. See FR-MST-08.
- [ ] **WP06-B1 (purchase): call `set_latest_prices(product, ProductPrices(...))`** from `pharmacy/services/masters/products.py`, before you commit, so the prices are saved or undone with the purchase. Prices are not typed on the product. Also mark a purchase line when its price differs from the product's latest price, **before** you set the new one (legacy `MRPLOCK`, `PTRLOCK`, `PRATELOCK`).
- [ ] **Tax rounding (D17): please confirm.** CGST and SGST are each rounded to 2 decimals on every line, then added. Your golden bill tests (WP07-T1) depend on it.
- [ ] **WP03-B4 (printed product list) and WP03-T1 can start now.** A product has `product.company` and `product.tax`, and the four latest prices. Most cases already have tests in `tests/core/masters/`.
- [ ] **New migration `wp03_products`**, on top of `wp03_taxes`.

### 2026-12-11, from Abhay: WP03-B3 (tax master)

- [ ] **Use `tax_for_code(session, code)`** from `pharmacy/services/masters/taxes.py` for every tax rate, for example in purchase (WP06). It returns `TaxRates(cgst, sgst, igst)`: `Decimal` percentages, so `2.50` means 2.5%. Save the rates on each purchase line, so a later rate change does not alter old purchases.
- [ ] **New migration `wp03_taxes`**, on top of `wp03_companies`. It also adds three starting codes: `GST0`, `GST5` and `GST18`. Tests that use `migrated_session` can rely on them.
- [ ] **No VAT or CST codes (D16).** Please say in chat if you disagree.
- [ ] **WP03-T1:** the tax lookup cases already have tests in `tests/core/masters/test_taxes.py`. Add only missing cases. The product part waits for WP03-B1.

### 2026-12-11, from Abhay: WP03-B2 (company, division, category, content)

- [ ] **New shared file `pharmacy/db/models/masters.py`.** Your WP4 models (customers, suppliers, routes and so on) go in the same file. Tell Abhay in chat before you edit it.
- [ ] **New migration `wp03_companies`.** Pull `develop` before you create a migration, so yours goes on top.
- [ ] **Use the new shared helpers; do not write your own.** `unit_of_work()` in `pharmacy/db/unit_of_work.py` for every service that changes data, and `clean_text()`, `next_code()`, `get_or_not_found()`, `ensure_unused()` in `pharmacy/services/masters/_common.py` for every master.
- [ ] **"Cannot delete if used" works by itself.** `ensure_unused()` finds every foreign key that points to the record. Do not add `ondelete` to a foreign key that means "uses", such as a customer's route. `ondelete="CASCADE"` is only for rows that belong to the record, such as a company's divisions.
- [ ] **Store master:** left out of WP03-B2. Abhay proposes that you build it in WP03-B4. Please confirm in chat.
- [ ] **WP03-T1:** most company, division, category and content cases already have tests in `tests/core/masters/`. Add the missing cases instead of repeating them.

### 2026-12-11, from Abhay: money is stored in rupees, not paise (D15)

- [ ] **The money rule changed. If you have started WP02-B3 with whole paise, change it before you go on.** `125.50` in the database means Rs 125.50.
  - Python: `Decimal`. Database: `Numeric(12, 2)`. Never `float`. No `_paise` columns or function names.
  - `money.py` now needs `to_rupees()`, `round_rupees()` (half-up, 2 decimals) and the percentage helper. The new wording is in `docs/TRACKER.md`, WP02-B3.
  - Always round through `money.py` before saving. SQLite does not round or reject extra decimals: it stores `1.005` as it is.
  - Add up and compare calculated totals in Python, not in SQL. SQLite does decimal sums as floats, so `0.10 + 0.20 = 0.30` is false there.
  - WP16-B2: `rupees_in_words()` takes the amount in rupees as a `Decimal`.

### 2026-12-10, from Abhay: after PRs #11 (WP00-4) and #13 (WP01-B3)

- [ ] **Tick your finished tasks** in `docs/TRACKER.md`, in your next branch: **WP00-2** (app window, PR #7) and **WP00-4** (CI, PR #11). Both are merged, but not ticked. Only you may tick your tasks.
- [ ] **WP00-4 "Done when" is not shown yet:** open a throwaway PR with a deliberately failing test, check that the CI check turns red, then close that PR without merging. Tick WP00-4 after that.
- [ ] **Branch names:** PRs #7 and #11 came from `aby/features`. Use one branch per task, named `wp/<nn>-<name>`, created fresh from `develop` (for example `wp/02-money`). Do not reuse an old branch for a new task.
- [ ] **CI works:** it ran on PR #13 and passed in about 2.5 minutes. From now on, a PR is merged only when its check is green.
- [ ] **Your next tasks, in this order:**
  1. **WP02-B3 (money)**: `pharmacy/common/money.py`, **rupees as `Decimal`, not paise** (D15, see the 2026-12-11 entry), half-up rounding (BR-03, BR-04). Everyone depends on it, so build it first.
  2. **WP02-B1 (settings)**: first agree with Abhay how the chosen data folder is remembered outside the database (see "For both" below).
  3. **WP02-B2 (numbering)**: document numbers issued inside a transaction, so two PCs never get the same number (decision D1).
  4. **WP01-T1 (security tests)**: WP1 is complete on `develop`, so it can start any time.

### 2026-12-10, from Abhay: WP01-B3 (activity log), merged in PR #13

- [ ] **Turn on the log file when the app starts.** In `pharmacy/ui/app.py` (your shared file), call `configure_logging(data_folder)` from `pharmacy/common/logging_setup.py` before the window opens. It writes `<data folder>\logsilling.log`. Use `suggest_data_folder()` from `pharmacy/db/engine.py` until WP02-B1 remembers the chosen folder.
- [ ] **Log every save and cancel in your services** (CLAUDE.md rule 10). Call `activity.log(session, user, screen, action, details)` from `pharmacy/services/security/activity.py`, **before** your service commits, so the entry is saved or undone together with the work. Example: `activity.log(session, user, "purchase", "Save purchase", "invoice 123")`. Never put a password in `details`.
- [ ] **WP01-T1:** build on `create_first_administrator()` in `users.py`; do not rewrite it. Most login, lockout and log cases already have tests in `tests/core/security/`, so add the missing cases instead of repeating them.
- [ ] **New shared files:** `pharmacy/common/logging_setup.py`, `pharmacy/common/errors.py`, and `pharmacy/services/security/permissions.py` (`require_administrator()`, for any service that only administrators may use).
- [ ] **New migrations:** `wp01_users`, `wp01_user_lock`, `wp01_activity_log`. Pull `develop` before you create a migration, so yours goes on top. Never edit these merged migrations.

### 2026-12-10, from Abhay: review of WP00-2 (PR #7)

- [ ] **`requirements.lock.txt` starts with a hidden BOM character** (PowerShell adds it when it writes a file with `>`). pip copes, but please save it as plain UTF-8. For example: `python -m pip freeze | Out-File -Encoding utf8NoBOM requirements.lock.txt` in PowerShell 7, or write the file from Git Bash.

### Decided, so do not build or change it (details in `AGENTS.md` sections 6 and 7)

- **No data import from the old `.MDB` files (Q9).** The shop starts with an empty database and types everything in. Do not build WP17. You do not need the Access driver.
- **Not built:** the `MEDICAL` form (Q12) and the e-return file (Q3, only if the client asks later).
- **Open, so do not build yet:** KFC cess (Q1) and a credit-limit block (Q5: warn only until decided).
- **Login rules (D14):** 5 wrong passwords lock the account until an administrator unlocks it; the last active administrator is never locked; passwords have at least 6 characters. Do not change them in WP01-T1; test them.
- **Printing:** A4 only (D9). **Email:** the shop's own Gmail (Q16). **Duplicated legacy logic:** follow the newer copy (Q18).
- **Product name:** "Billing Software". Never the client's name, anywhere.

---

## For both (to agree in chat, then record in `docs/DECISIONS.md`)

- [x] (agreed 2026-12-12) **Data folder memory (D18):** Abhay and Aby approved `%LOCALAPPDATA%/Billing Software/config.json` to remember the chosen database folder outside the database. Use `pharmacy.config`; never hardcode the user's profile path.
- [x] (agreed 2026-12-12) **Store master:** Aby builds it in WP03-B4. WP03-B2 is ticked.
- [x] (agreed 2026-12-12) **Bill tax rounding (D17):** CGST and SGST are rounded separately on each line. Recorded in `docs/DECISIONS.md`.
- [x] (done 2026-12-12) **WP17:** the data-migration tasks are dropped from `TRACKER.md` (decision Q9).
- [ ] **New tasks:** opening stock entry and opening customer and supplier balances (needed because the shop starts empty). Decide owners and add them to `TRACKER.md`. Answer under question A4 above.

---

**B28 (2026-12-19). WP08-B2 customer damage, expiry and breakage return (`FrmsalesreturnD`): rules requested from Abhay**

Aby asks you to answer each point, with the date, after reading `FrmsalesreturnD` in your read-only legacy source. The tracker only says: "separate return type; stock is written off, not returned to sale stock". The source is not on Aby's PC, so each point has a **proposal**, not an agreed rule. Nothing is built until you answer. Customer returns of damaged goods are separate from the shop's own damage entry (B26 answer 7).

1. **Link to the bill and quantity limit.** Proposal: like WP08-B1, linked to one saved bill, and quantities capped by what the bill sold less every earlier active return of either kind (normal and damage together).
   - [x] Answer (Abhay): Link to one saved bill and cap the quantity, as you propose. Note: the old program needs no bill (the reference number is optional and there is no limit), so goods sold before the new program starts cannot be returned this way. (Abhay, 2026-12-19)
2. **Stock effect.** Proposal: stock does not change, because the sale already took it and a damaged item must not go back on sale. No `StockMovement` row is written, since a row cannot have a change of 0. The document is the only record. Is a stock-history trace wanted?
   - [x] Answer (Abhay): Agreed. No stock change and no stock movement row; the document is the record. The old screen adds nothing to stock, and the stock register leaves these returns out. (Abhay, 2026-12-19)
3. **Value, GST and discount.** Proposal: use the WP08-B1 calculator unchanged (whole-bill-only GST, discount and rounding split). Does the old damage screen refund the same amounts as a normal return?
   - [x] Answer (Abhay): Use the WP08-B1 calculator unchanged, so both return screens refund the same way. This is not the old calculation (quantity x sale rate, less line discount, plus GST when "GST applicable" is ticked, less a typed discount percentage). (Abhay, 2026-12-19)
4. **Type and numbering.** Proposal: one document with a type per document (damage, expiry or breakage), and its own yearly series (`CounterName.DAMAGE_RETURN`), apart from `CounterName.RETURN`. Or one type per line? Or share the `RETURN` series?
   - [x] Answer (Abhay): One kind only, marked as a damage return, sharing `CounterName.RETURN`. No separate damage, expiry or breakage choice and no new series, as in the old program. (Abhay, 2026-12-19)
5. **Dates and cancellation.** Proposal: date not before the bill and not after today, as WP08-B1. Cancel keeps the record and its number and changes no stock. An active damage return blocks bill edit and cancel, as normal returns do.
   - [x] Answer (Abhay): Agreed. (The old program cancels a note only while it is not used in a bill or receipt, and keeps it marked cancelled.) (Abhay, 2026-12-19)
6. **Credit bills and settlement.** Proposal: the same as WP08-B1; settlement waits for credit notes (WP08-B3).
   - [x] Answer (Abhay): Agreed. A cash note is settled at once; a credit note is adjusted later against bills or receipts. Settlement waits for WP08-B3. (Abhay, 2026-12-19)
7. **Reports.** Proposal: the sales return reports (WP11-B2) and `net_sales` include damage returns, with the type shown. Or leave them out?
   - [x] Answer (Abhay): Include them in the bill-wise return report and in `net_sales`, with the kind shown. Leave them out of the return register, as the old program does. (Abhay, 2026-12-19)
8. **Shared files.** New table and migration after the current head; `db/models/sales.py` and `numbering.py` change. Are they free?
   - [x] Answer (Abhay): Yes, free. No open branch of mine changes `db/models/sales.py` or `numbering.py`. (Abhay, 2026-12-19)

## For Abhay

### 2026-12-19, from Aby: WP12-B3 purchase reports and remaining prerequisites

- `reports/purchase.py` provides `register_table`, `ledger_table`, `return_ledger_table` and `supplierwise_table`, each taking a session, inclusive date range and optional `supplier_id`. Each returns an exportable `Table`. Purchase dates are entry dates, as in your tax register. Return dates are the return's own dates.
- Cancelled documents are excluded. Register and supplier totals use saved header charges, rounding and net amounts. Item ledgers use saved line prices, amounts, batch numbers and expiry dates, with current product codes and companies through product IDs. Return GST remains separately shown for reference under the existing WP06-B3 treatment.
- Nine tests in `tests/core/purchase/test_reports.py` cover header versus line totals, filters, cancellation, snapshots after batch edits, product transfers, IGST, financial-year references, invalid periods and empty CSV exports.
- Local validation passed on 2026-12-19: 1574 tests, `ruff check .`, `ruff format --check .` and `git diff --check`. Pytest reported the existing SQLite expression-index reflection warning in `test_changes_migration.py`. Changes are local on `wp/12-purchase-free-excess-reports`.
- Please answer B31 for free reports and the sales-purchase-stock layout. Excess and shortage ledgers also await the WP08-B5 document interfaces. WP12-B3 stays open. WP08-B3 continues to wait for your existing answers.

### 2026-12-19, from Aby: WP12-B2 batch and expiry reports (no migration)

- [ ] `pharmacy/reports/batches.py` is new and reads only. Questions are in B30; the zero-stock reset is not built until you say what it does. The B29 text (WP12-B1 questions) had been lost in the merge `d22e252`, so I restored it above. Please check the merge did not drop anything else of yours.

### 2026-12-19, from Aby: year-end now carries the opening cash (WP14-B3 review point 3)

- [ ] Done as you asked: `close_financial_year` writes `daybook(old, opens_on).opening` into the new file's `cash_opening_balance`, so the new year's day book starts from the cash in hand, not Rs 0. Two tests added to `tests/core/closing/test_year_end.py` (cash sale, cash receipt and an opening setting; and a year with no cash activity). No migration. `year_end.py` now imports `reports/daybook.py`. Your other WP14-B3 point (year-end refused after any stock moves after 31 March) is still open: tell me if you want it changed to refuse only when bills exist after the date.

### 2026-12-19, from Aby: reopen a closed day (WP14-B1 review point 1)

- [ ] Done: `reopen_sales_day(session, administrator, day)` in `services/closing/daily.py`. Administrator only, removes the day's closure, writes an activity row, refuses a day that is not closed. It takes no backup, and other closed days stay closed. Four tests added to `tests/core/billing/test_daily_closing.py`. No migration. I left closed days in the settings table, as you said that only needs changing if reopen was added anyway; tell me if you want the small table. Your other WP14-B1 point (edit and cancel on a closed day) is still open and is my decision to give.

### 2026-12-19, from Aby: WP12-B1 stock reports (no migration)

- [ ] `pharmacy/reports/stock.py` is new and reads only. It uses `stock_register` from your `reports/uploads.py` without changing it. Questions are in B29. Your WP12-T1 can start on the register, closing register, ledger and valuation.

### 2026-12-19, from Aby: WP10-B2 company returns and damage entries (new migration)

- [ ] **New migration `wp10_company_returns`** after `wp14_monthly_rollover` (the head was no longer `wp14_drive_backups`). Adds `company_returns`, `company_return_lines`, `damage_entries` and `damage_entry_lines` to `db/models/claims.py`, a new `Reason.COMPANY_RETURN`, and `CounterName.COMPANY_RETURN` and `DAMAGE`. `services/claims/claims.py` now also refuses claim edit and cancel while an active company return uses a claim line.
- [ ] Built on your B26 answers, marked `# ASSUMPTION B26`. Two readings to confirm: (1) "within one financial year" in answer 6 is not enforced beyond a valid date, because a return is never edited; (2) a claim line is not capped by its claim quantity, only by batch stock, as answer 2 says.
- [ ] Please review WP10-B2.

### 2026-12-18 — WP14-B3 year-end and compact from Aby

- Aby approved the written Q10 default for this backend. New-year opening stock equals the prior year's closing stock, saved stock history fields carry over, and prior invoices and balances remain readable in the prior-year database.
- WP14-F1 can call `year_end.close_financial_year(session, administrator, march_31, new_data_folder)` with a new folder under an existing parent. It validates the cut-off and stock history, creates and checks a separate migrated database, and returns its path, the previous database path and 1 April. The existing database stays available. WP14-F1 owns selection of the active year and opening prior files. Prior-year receivables and payables remain in the prior-year file.
- `compact.compact_database(session, administrator)` checks integrity and references before and after SQLite compaction. It refuses pending changes and reports failed checks. It logs a completed compact in the same database.

### 2026-12-18 — WP14-B2 monthly rollover from Aby

- Aby confirmed that he notified you before the shared product model and migration edits. Migration `wp14_monthly_rollover` follows `wp14_drive_backups`. It adds four whole-unit counters with zero defaults to existing products.
- WP14-F1 can use `monthly.last_monthly_close_date(session)` and `monthly.close_month(session, user, close_date)`. Closing copies the live product stock to opening stock, shifts both opening stock snapshots, and stores paid units from active bills dated from the start of the month through the closing date. The snapshots, closing date and log entry commit together. A second close for the same or an earlier month is refused.
- The December example is in `tests/core/billing/test_monthly_rollover.py`: an opening stock of 120, 15 units added and 40 sold leave an opening stock of 95. LM1 becomes 120, LM2 becomes 100, LMSALE becomes 40, and the close date becomes 31 December 2026. This provides the monthly rollover case for WP14-T1.

### 2026-12-18 — WP14-B1 daily sales closing from Aby

- WP14-F1 can read `daily.current_billing_date(session)`, check `daily.is_day_closed(session, day)`, and call `daily.change_billing_date_to_today(session, user)`. The date defaults to the system date until a date change or closing saves it.
- Call `daily.close_sales_day(session, user, day)` with the date displayed to the user. It commits the closure and its activity entry before taking the automatic local backup. It returns the backup path. If the backup fails, the date stays closed and the user can retry with the existing local backup action.
- Saving cash and credit bills or moving an existing bill to a closed date is refused. The closure check runs in the bill transaction, so a refused save leaves the bill counter and stock intact. The automatic backup uses the existing local backup permissions.

### 2026-12-18 — WP14-B6 encrypted Drive backup from Aby

- Aby confirmed that he informed you before the shared migration/model-registration edits. `wp/14-encrypted-drive-backup` builds on WP14-B5 connection commit `222022c`, now merged into `develop` through PR #170 (`b604bf4`). The B6 branch was updated onto that merged history before its push. Migration `wp14_drive_backups` follows `wp10_expiry_claims`, creates `backup_log` and registers `models/backup.py`.
- Call `gdrive.backup_to_drive(session, administrator, password)` from the backup worker with its own session after saving screen changes. It reuses `local.create_local_backup`, writes a `.zip.enc` alongside the snapshot, reconnects through WP14-B5, and uploads to the app-created `PharmacyBackups` folder. Both local artifacts are retained. `DriveBackupResult` exposes `backup_log_id`, `local_backup`, `encrypted_backup`, `file_id`, `retention_candidates` and `warning`.
- `crypto.encrypt_backup(source, destination, password)` and `decrypt_backup(source, destination, password)` use a new destination file. Format v1 is `header || ciphertext || 16-byte GCM tag`. The big-endian `!8sBI16s12s` header contains `BILLBKUP`, version 1, 1,200,000 iterations, a random 16-byte salt and random 12-byte nonce. PBKDF2-HMAC-SHA256 derives a 32-byte AES-256-GCM key from the exact UTF-8 password. The header is authenticated, and the ZIP contains exactly `billing.db`. Decryption authenticates the complete encrypted archive before publishing database bytes. Use this helper for WP14-B8, then call the existing local-restore service. [Cryptography GCM reference](https://cryptography.io/en/stable/hazmat/primitives/symmetric-encryption/)
- Drive uploads use 1 MiB resumable chunks, bounded HTTP timeouts and SDK retries. Each attempt persists its generated Drive ID before sending content. Lost responses and ID conflicts are reconciled against that same ID, checking checksum, byte count, parent folder and app properties. `retry_drive_backup(session, administrator, backup_log_id)` reuses the saved encrypted file and reserved ID after verifying its SHA-256 fingerprint. Restore still needs the original encryption password. Conditional database updates preserve a concurrent worker's reserved ID and successful status. [Google resumable-upload and generated-ID guidance](https://developers.google.com/workspace/drive/api/guides/manage-uploads)
- `BackupLog` records `pending`, `succeeded` and `failed` attempts, their user, local paths, encrypted-file fingerprint, remote references, timestamps and plain-language error. Read the last successful Drive backup from rows with `status == "succeeded"` and `completed_at`. An audit failure after upload leaves the pending attempt and reserved ID available for a safe retry. Upload failures keep the local snapshot and encrypted copy, record the failure and show a sanitized message.
- After a verified upload, `DriveStorage.backups()` follows every list page and passes marked app-created binary files as `DriveBackup(file_id, created_at)` into your existing `backups_to_delete`. WP14-B7 can consume `result.retention_candidates` for deletion. A failed lookup sets `result.warning` while preserving the successful backup.
- Offline tests cover the complete upload/download/decrypt byte comparison, corruption/password/header failures, streaming and temporary-file cleanup, administrator checks, retained local artifacts, revoked/missing access, safe retry after ambiguous outcomes or audit failures, concurrent reservations/status changes, folder reuse and filtered/paged retention lookup. The live Google account check needs the private Desktop OAuth file under D3. WP14-B6 stays unchecked pending CI, review and live acceptance.
- Validation on 2026-12-18 passed all 1441 project tests, including 66 new encryption/upload cases. Ruff lint, formatting, schema/migration guards and diff checks passed. The existing purchase-migration expression-index reflection warning remains.

### 2026-12-18, from Aby: WP14-B5 Google Drive connection backend

- `wp/14-google-drive-connect` adds `pharmacy/services/backup/gdrive.py`. The public calls are `connect_drive(session, user, client_file)`, `drive_client(session, user)`, `disconnect_drive(session, user)` and `is_connected(session, user)`. Every call checks the current administrator flags. Save pending screen changes before calling these services, and call outside a document unit of work. Browser/network calls should run on the backup screen's worker.
- `connect_drive` accepts the private Google OAuth Desktop app JSON path, opens browser sign-in using PKCE and an ephemeral loopback port, and requests only `drive.file`. The sign-in has a three-minute timeout. The per-Windows-user shop connection is saved under the `Billing Software Google Drive` service and `connection` account in the explicitly selected Windows Credential Manager backend. Credential JSON includes the refresh token and client configuration needed to reconnect after restart.
- `drive_client` returns the Drive v3 SDK client using saved credentials, refreshing and persisting them when expired. A revoked grant asks for a new connection, while temporary failures preserve the saved connection. `is_connected` checks stored presence without contacting Google. `disconnect_drive` removes the local credential and is safe to repeat. These calls serialize credential changes within the process. Connect, refresh and disconnect write sanitized activity entries, with vault compensation if audit persistence fails.
- OAuth library logging is suppressed during sign-in and refresh because the SDK can log authorization codes and tokens. SDK/vault failures become plain-language errors. Fifty-one tests use fake Google adapters and a fake credential store, covering restart, scope restrictions, expired/revoked tokens, stale or deleted administrator access, failed sign-in, vault/audit failures, SDK configuration and secret-free logs.
- Please supply the Desktop OAuth client file privately under D3 so the real-account connect, app-restart reconnect and disconnect acceptance checks can be performed. WP14-B5 stays unchecked until those checks and review are complete. WP14-B6 will use your existing `DriveBackup` retention interface after successful upload.

### 2026-12-18, from Aby: WP08-B1 date validation and API review fixes

- `wp/08-sales-return-review-fixes` applies both items from your review of PR #162. `_prepare` now refuses return dates before `bill.bill_date` and after today, so both preview and save enforce the same inclusive date interval. The optional keyword-only `today` on preview/save defaults to the local system date, following billing's existing fixed-date testing pattern.
- Thirteen regression cases cover your 2025-01-01/2035-01-01 examples, the days immediately outside each boundary, bill-day/intermediate/today acceptance and the default system clock. Rejected preview/save requests preserve stock, return rows, counters and activity logs. The financial-year numbering test now explicitly simulates 2027-04-01 for its next-year operation. All 45 sales-return service cases pass.
- Matching API notes were added to `AGENTS.md` and `CLAUDE.md`, documenting the service calls, date bounds, transaction/stock/log ownership, `CounterName.RETURN`, historical snapshots, cancellation filtering and active-return bill guards. Credit-note settlement is still WP08-B3. CI and your review remain pending, so WP08-B1 stays unticked.
- Validation on 2026-12-18 passed all 1294 full-suite tests, ruff lint, formatting and diff checks. The existing SQLAlchemy expression-index reflection warning remains in the purchase migration test.

### 2026-12-18, from Aby: WP14-B4 local backup and restore backend

- `wp/14-local-backup-restore` adds `services/backup/local.py` with `create_local_backup(session, user) -> Path` and `restore_local_backup(session, administrator, backup_file) -> RestoreResult`. Backup files use the configured backup folder, a shop-local timestamp and unique suffix. Every new snapshot, including the pre-restore safety copy, uses SQLite's online backup API and includes committed WAL data. Completed snapshots are published after the copy succeeds, and backup activity is logged.
- Restore rechecks the current administrator's active/unlocked status, imports the completed selected artifact into private staging, checks integrity/foreign keys and migration history, and upgrades known older schemas in staging. The original selected file is preserved, including read-only backups. Fixed SQLite maintenance pragmas and the online API live in the new `db/backup.py` helper. Every SQLAlchemy engine uses `create_db_engine`; the engine factory and shared UI files were not edited.
- Restore closes the caller's session and refuses replacement if other pooled connections remain open. A checkout guard blocks new background connections while it takes the timestamped `before_restore_*` safety copy and replaces the database. The restored copy includes an activity entry naming the acting administrator, even if that account did not exist in the older backup. Failure before replacement preserves the current database; a completed safety copy is retained if replacement fails.
- A successful `RestoreResult` exposes `database`, `safety_copy` and `restart_required=True`. The original engine refuses further checkouts after success. The backup screen in WP14-F2 must close other screens/transactions before calling restore, show the safety-copy location and restart the application on success. Local backup requires the caller to finish its current edits first; daily closing calls it after its closing transaction commits. The installer must bundle the existing Alembic scripts used to validate and upgrade staged older backups.
- Thirty focused cases in `tests/backup/test_local.py` pass, covering WAL snapshots, settings/unique filenames, empty-file restore, older-vs-newer bill totals, read-only/invalid/truncated/older-version backups, administrator access, pending transactions, audit failure, connection guards, late commits, replacement failure and concurrent backups. Application screens remain in Phase 4. CI and your review remain pending, so WP14-B4 stays unticked.
- Validation on 2026-12-18 passed all 1324 full-suite tests after integrating the merged WP08-B1 review fixes, plus ruff lint, formatting and diff checks. The existing SQLAlchemy expression-index reflection warning remains in the purchase migration test.

### 2026-12-16, from Aby: please answer all WP10-B2 questions in B26

- Aby asks you to answer every B26 topic above, with the date, before company-return and stock-damage persistence is implemented. The questions cover claim linkage/adjustment, eligibility/quantity limits, saved prices/GST/discounts, counters/stock reasons, cancellation/editing, dates, damage scope/fields, reporting/settlement and shared files.
- The SRS and tracker specify stock removal and expiry-return cancellation but leave these details open. No local legacy form source was found to resolve them. The existing stock posting, claim snapshots, numbering and unit-of-work helpers will be reused once the rules are confirmed. Please identify which answers are provisional and need shop/accountant confirmation.
- Work is recorded on `wp/10-expiry-return-damage`. WP10-B2 stays unticked. No application model, migration, counter or stock rule has been changed for this task while its business rules are pending.

### 2026-12-16, from Aby: WP10-B1 expiry claims

- `wp/10-expiry-claim-entry` builds on the completed sales-return work and latest fetched `develop`. It adds `ExpiryClaim`/`ExpiryClaimLine` in `db/models/claims.py`, registration and migration `wp10_expiry_claims` after `wp08_sales_returns`. The sales-return dependency is merged into `develop` through PR #162. Your B25 answer is copied into Questions and answers above, with the stock/value choices attributed to Aby and your corrected adjustment rules attributed to you.
- `services/claims/claims.py` supplies `ClaimRequest`/`ClaimItem`, `preview_claim`, `save_claim`, `request_for_claim`, `preview_edit`, `edit_claim`, `set_adjusted`, `cancel_claim`, `claim_for_id`, `search_claims` and `claim_print_data`. Preview returns amounts plus stock warnings. Callers show the warnings and may proceed with save. New lines start at the saved batch purchase rate without GST. Editing supports quantity/rate changes while preserving original batch/expiry/MRP snapshots for lines reconstructed by `request_for_claim`.
- B25 is marked as an assumption in code. Any batch is eligible. Quantities must be positive whole numbers. Stock warnings compare the selected quantities per batch with current stock and ignore other claims. Claim operations preserve stock. `set_adjusted` changes only whole-line flags, atomically. Adjusted lines block edit/cancel until unmarked. Cancellation retains the record and issued number. `CounterName.CLAIM` numbers restart by financial year. Every write uses the shared unit of work and activity log.
- Editing retains claim date, company and issued number while changing its lines. `claim_print_data` reads saved batch/price/name/packing snapshots and current product codes, so old claims follow product transfers. Header/line tables retain company/product/batch foreign keys, and lines store neither product code nor company. The copy includes cancellation and adjustment flags.
- The existing calculator and its 21 tests from `wp/10-expiry-claims` are reused. There are 39 workflow cases covering quantities, warnings, stock preservation, adjustment, editing, cancellation, historical snapshots, product transfers, stale sessions, concurrent numbers and rollback. All 65 focused claim/migration checks pass. CI, your review and shop confirmation remain pending. WP10-B1 stays unticked.
- Validation: all 1275 full-suite tests passed, with ruff lint, formatting and diff checks passing. Migration guards confirm one head, matching models and upgrade/downgrade. The existing purchase migration expression-index reflection warning remains.

### 2026-12-16, from Aby: WP08-B1 saved sales returns

- `wp/08-sales-return-entry` adds `SalesReturn`/`SalesReturnLine` in `db/models/sales.py`, model registration and migration `wp08_sales_returns` after `wp06_supplier_debit_notes`. Your B21 follow-up clearance is recorded on its answer line. Aby confirmed in chat that he informed you before the shared-file edits. Expiry claims must build their migration after `wp08_sales_returns` once this branch is merged.
- `services/returns/sales_returns.py` supplies `ReturnRequest(bill_id, return_date, items)` with calculator `ReturnQuantity` items, plus `preview_return`, `save_return`, `cancel_return`, `return_for_id` and `search_returns`. Saving/cancelling owns its unit of work, stock posting and activity log. `CounterName.RETURN` numbers restart by financial year and cancelled numbers stay issued. A bill-row lock serializes remaining-quantity checks, cancellation and bill edit/cancel. Billing refuses edits/cancellation while an active return exists.
- Saved header `product_value`, `cgst`, `sgst`, `net` and `full_bill` follow the confirmed whole-bill GST policy. Lines preserve original bill batch/expiry/MRP/rate/HSN/tax-rate snapshots, with `product_id` and `batch_id` foreign keys. Cancelled history survives bill-line replacement through a nullable source-line link, as for purchase returns. Read saved amounts when printing/reporting. Products follow transfers through `product_id`. Default search excludes cancelled returns.
- Returns are now available for your WP11 sales reports, tax registers, Viva and accounts integration. Use active `SalesReturn` rows and their saved lines, with financial-year references. Receipt balances are unchanged by this work. Credit-note settlement, cash refunds and the UI retain their agreed separate scope.
- There are 32 integration cases in `tests/core/returns/test_sales_returns.py`, including concurrent over-return prevention, stale cancellation, multi-batch cancellation rollback, historical snapshots and partially paid credit bills. CI and your review remain pending, so WP08-B1 stays unticked.
- Validation: all 1212 full-suite tests passed, including 207 focused return/billing/migration checks. Ruff lint, formatting and diff checks passed. The migration guards confirm one head, matching models and upgrade/downgrade. The existing purchase migration expression-index reflection warning remains.

### 2026-12-16, from Aby: WP16-B1 receipt PDF generator

- B25 has partial answers from Aby above. Added `services/claims/calculator.py`: `calculate_claim` takes `ClaimLineInput(quantity, rate)` and returns exact line totals plus the claim total, with no GST. Initially the caller supplies the saved purchase rate; adjusting quantities/rates recalculates from the new inputs.
- The arithmetic accepts exact numeric quantities without deciding the still-open entry/eligibility policy. It rejects inexact money, floats, invalid numbers and amounts beyond Numeric(12, 2). All 21 focused cases pass.
- Persistence, numbering integration, copy data, adjustment/cancellation services, stock eligibility and the screen remain unbuilt. No shared model-registration file or migration was edited because the chat announcement is still pending. WP10-B1 stays unticked.
- Validation: all 1195 full-suite tests passed, including the 21 new calculator cases; ruff lint/format and diff checks passed. The existing expression-index reflection warning remains.

### 2026-12-15, from Aby: WP08-B1 whole-bill refund calculator

- `services/returns/sales_calculator.py` provides `SoldLine`, `ReturnQuantity`, `ReturnHistory` and `calculate_return`, building on `calculate_refund`. It uses original saved line values supplied by the caller. An entire product or batch line alone does not qualify for GST when other bill lines remain. Every original paid/free quantity must come back together, with no earlier active return, for GST to be included.
- Implements the discount/rounding clarification recorded above. Free goods carry no refund; paid/free return limits are separate. Earlier active refunds cap remaining product value; the final paid return gets the remainder. Invalid selections/history and unusual negative allocated product values are refused with plain messages.
- This is calculation only. Aby has not yet made the required chat announcement for migration/model-registration edits, so no model, migration, stock-saving service, bill guard, settlement or screen was changed. New calculator tests and the existing refund tests pass (72 cases); the database/stock part of WP08-B1 remains unbuilt.
- Validation: all 1163 full-suite tests passed, including 34 new whole-bill valuation cases; ruff lint/format and diff checks passed. The existing expression-index reflection warning remains.

### 2026-12-15, from Aby: WP09-T1 oldest-first allocation and aging tests

- Added ten cases in `tests/core/receipts/test_allocation_aging_flow.py`: a newer Rs 50 bill is saved before an older Rs 100 bill, then Rs 120 pays the older bill in full and leaves Rs 30 on the newer one. Separate-session checks verify persisted allocation, outstanding aging and ledger agreement. Cancelling the receipt restores both balances to their original age groups.
- Partial-payment/cancellation cases cover 0/35/36/40/60/61/90/91 days; a time progression case checks the same remaining Rs 80 moves between aging groups without changing the amount owed. These complement the earlier four payment-flow cases and your existing receipt/aging tests. No service, model, migration or shared helper was changed. WP09-T1 stays unticked pending CI and your review.
- Validation: all 40 receipt tests and all 1129 full-suite tests passed; ruff lint/format and diff checks passed. The existing expression-index reflection warning remains.

### 2026-12-15, from Aby: payment-receipt example verified (WP09-T1)

- Aby selected payment receipts rather than credit notes: a customer owes Rs 100, pays Rs 20 and still owes Rs 80. Your receipt services already implement this, so no WP09-B1 service or shared file was changed.
- Added `tests/core/receipts/test_partial_payment_flow.py`: cash/cheque/DD persistence, bill allocation, outstanding/aging and ledger agreement, paying the remaining Rs 80, cancellation restoring debt, and refusing Rs 80.01 without consuming a receipt number. All four focused cases pass. WP09-T1 stays open pending the remaining scope, CI and review.
- Validation: all 1119 full-suite tests passed; ruff lint/format checks passed. The existing expression-index reflection warning remains.

### 2026-12-15, from Aby: WP06-B5 supplier debit notes

- Implements your B20 answer: a note with full amount Rs 1,000, discount Rs 100 and final amount Rs 900 reduces supplier debt by Rs 100 only. The code marks this `# ASSUMPTION B20`; accountant confirmation is still pending.
- Aby confirmed in chat today that he told you about the new migration. He also approved allocating the discount to selected purchases, capped at each unpaid balance. This adds `wp06_supplier_debit_notes` after `wp13_account_transfers`; the existing purchase model module registers the new tables without changing `models/__init__.py`.
- `services/purchase/debit_notes.py` provides `calculate_debit_note`, `DebitNoteRequest`, `DebitNotePart`, `save_debit_note`, `cancel_debit_note`, `debit_note_for_id` and `search_debit_notes`. Saving/cancelling owns its transaction, yearly supplier-debit-note number and activity log. Stock is unchanged. Cancellation retains the document and allocations, and restores dues.
- `purchase_dues` now includes `debited`; payments use the reduced balance. Active allocated debit notes block purchase edits/cancellation until the notes are cancelled. The service reuses Aby's `_lock_supplier_purchases` from `payments.py` to serialize balance changes. The supplier payment report remains yours under B19; accounts posting of supplier debit notes is separate integration work.
- Validation: all 1115 full-suite tests passed, including 37 new debit-note cases, concurrent allocation, rollback, cancellation and existing-payment/return deductions. Ruff lint/format and diff checks passed; migration guards confirm one head and schema agreement. CI and your review remain pending; WP06-B5 stays unticked.

### 2026-12-15, from Aby: WP16-B2 (amount in words) is ready

- [ ] `rupees_in_words(amount: Decimal) -> str` is in `pharmacy/common/rupees.py`. No migration. It rounds to paise and rejects floats, ints and negatives. Example: `Decimal("1250.50")` gives `Rupees One Thousand Two Hundred Fifty and Fifty Paise Only`. The text already ends with "Only", so do not add it again in `bill_print_data`.
- [ ] **Check the wording** against a printed legacy bill: I could not read `RUPEES.bas`. If it differs, change it in that one file.
- [ ] WP07-B5 can now add the amount in words (for the rounded net amount).

### 2026-12-14, from Aby: main/develop return conflict resolution prepared

- GitHub's `main <- develop` comparison has six conflicts: `docs/HANDOFF.md`, `docs/TRACKER.md`, the two purchase-return service/calculation files and their two test files. The original return implementation reached main as `22d68c4` and develop as `f494a8b`; develop also contains the approved product-only return-value update. This history produces add/add conflicts even though the purchase-return migration itself is identical on both branches.
- Resolution branch `wp/06-main-develop-resolution` starts from `origin/main` at `2fdf45e`, applies the six-file content difference from `origin/develop` at `fb8d00d`, and retains both developers' notes and answers. It preserves approved supplier-return pricing and the separately approved customer-refund policy already present on both branches. No migration, protected rule, other developer's task or protected branch was changed.
- All 995 full-suite tests, lint, formatting and whitespace checks passed on the resolved content. The existing expression-index reflection warning remains in the purchase-change migration test. This branch is for review against main; main/develop have not been merged by Aby's tool. The separate WP06-B3 date/API-documentation review items remain pending.

### 2026-12-14, from Aby: WP08-B1 customer refund calculation

- Added `services/returns/refund.py` on branch `wp/08-sales-refund-policy` from `develop` at `3ece851`, in an isolated worktree so the uncommitted WP06 supplier-return changes are preserved. `calculate_refund(purchased_quantity, returned_quantity, product_value, gst_amount, *, previously_returned_quantity=0, previously_refunded_product_value=Decimal("0.00"))` returns `RefundAmounts` with product value, included GST and total in Decimal rupees. It uses saved values supplied by its caller, never current master prices or tax rates.
- Implements Aby's clarification above: GST only on a full single return. Previous active partial returns limit remaining quantity/value but do not make a later return eligible for GST. The last partial return receives any remaining product-value paise, without GST. Negative/over-return quantities, non-exact money, over-refunds and inconsistent empty history are refused.
- This is the calculation component only: sales-return persistence, bill/line linkage, stock posting, credit-note settlement, cash payment and the screen are not implemented. The eventual WP08-B1 service must supply saved after-discount values and history from the same original sale; free quantities, bill discount/rounding allocation and mixed-product bill grouping still need their documented service rules before integration. No model, migration, shared helper or supplier-return code was edited in this branch; WP08-B1 stays unticked.
- All 38 focused policy tests and all 944 full-suite tests passed, covering partial, full single and split returns, the original Rs 200 total, rounding, history limits and invalid inputs. Lint, formatting and diff checks passed. The existing SQLite expression-index reflection warning remains in the purchase-change migration test. CI/review/merge remain pending.

### 2026-12-14, from Aby: WP06-B4 purchase orders

- Branch `wp/06-purchase-orders` starts from updated `develop` at `9e4e2ec`. B17 scope and B18 migration clearance were followed; Aby confirmed the required chat announcement before editing migrations. New autogenerated/reviewed migration `wp06_purchase_orders` follows `wp06_purchase_changes`, adding only `purchase_orders` and `purchase_order_lines`. Generation used a temporary database; no shop data or merged migration was changed. Any later purchase-return migration must follow this one if orders merge first.
- `pharmacy/services/purchase/orders.py` supplies `OrderItem`, `OrderRequest`, `save_order`, `order_for_id`, `search_orders`, `cancel_order` and `order_print_data`. `save_order`/`cancel_order` commit by themselves using `unit_of_work`; activity entries and separate `CounterName.PURCHASE_ORDER` numbering are atomic with the document. Order numbers restart each financial year and cancelled numbers remain issued. Search supports company, inclusive dates and OPEN/CANCELLED status; without a status filter it includes both.
- Orders contain positive whole-number quantities for products of one company, optional notes, and saved company name/product name/packing snapshots. Printing never reads current master descriptions. No stock or latest-price updates, prices/taxes, order editing or purchase conversion were added. Repeated cancellation is refused, including from a stale session. Product IDs remain foreign keys, with no copied product codes or line company fields. The technical quantity ceiling is the portable signed 32-bit integer limit.
- `pharmacy/pdf/purchase_order.py` supplies `build_order_pdf(order_print_data(session, order_id)) -> bytes`: A4 output with wrapped descriptions, repeated table headers, status and page numbers, including clearly marked cancelled copies. It writes no files and opens no printer. The PySide6 screen and Windows print dialog belong to WP06-F1.
- Reuses the approved master helper `get_or_not_found` from `masters/_common.py`. Tests cover persisted data, no changes to existing purchase stock/prices/history, invalid inputs, independent yearly numbers, save/cancel rollback, stale cancellation, search, historical snapshots after master edits/product transfer, and multipage A4 PDF content. All 873 full-suite tests passed (26 new order/PDF cases plus the additional numbering-series case); `ruff check .`, `ruff format --check .` and `git diff --check` passed. The existing SQLite expression-index reflection warning remains in the purchase-change migration test. CI/review/merge remain pending; WP06-B4 stays unticked.

### 2026-12-13, from Aby: fixed WP06-B2 multiple migration heads

- CI's `Multiple head revisions` failure came from `wp06_purchase_changes` and the newer `wp09_releases` both following `wp06_purchase`. With Aby's explicit approval, the task branch now integrates `develop` at `7db6498`, and the unmerged purchase migration follows `wp09_releases`. The chain is `wp06_purchase -> wp09_releases -> wp06_purchase_changes`. The merged release migration was not edited.
- `alembic heads` now returns only `wp06_purchase_changes`. All 117 targeted purchase/migration checks and all 846 full-suite tests pass; lint, formatting and whitespace checks pass. Existing one-head, schema-match and downgrade/upgrade guard tests are unchanged. No real database was upgraded during validation.
- The original pre-merge migration-chain warning below is resolved by this fix. GitHub CI still needs to confirm the pushed revision; WP06-B2 remains unchecked pending CI, review and merge.

### 2026-12-13, from Aby: WP06-B2 implemented; purchase-entry review fixes included

- B13 and B14 are answered: your migration go-ahead was used, and entry-date edits are now allowed within the original financial year while retaining the purchase number. New migration `wp06_purchase_changes` now follows `wp09_releases` after the migration-chain fix above; it adds `is_cancelled` using `op.add_column`, preserving the existing purchase header indexes. No merged migration changed.
- `entry.py` adds `request_for_purchase`, `edit_purchase` and `cancel_purchase`. The request helper reads line snapshots; identified existing lines retain saved tax rates when their product/tax code is unchanged. Edits reverse the old stock before posting separate replacement batches and preserve the document ID/number/creation time. Insufficient source stock refuses the operation and rolls back every change. Cancellation retains the original document and lines, posts opposite movements, excludes it from default search and never releases its number for reuse.
- Aby confirmed the price choices recorded above. Cancellation restores the newest remaining paid purchase by entry date, purchase number and last matching line, retaining current prices if none remains. Editing applies paid-line prices even for an older purchase; removing a product leaves its current prices alone. After your review, Aby also confirmed that free-only lines do not update latest prices and expired purchases require confirmation defaulting to No. `save_purchase`/`edit_purchase` accept `confirmed=True` for a retry after `ConfirmationNeeded`; expired-stock checks use the later of entry date and today, with an injectable `today` for tests.
- Fixed duplicate active invoices using supplier ID, normalized invoice number and calendar year of invoice date, excluding cancelled purchases. Both service validation and the explicit expression/partial unique index protect this. The migration refuses pre-existing duplicates before changing schema or deleting anything; such data needs correction before upgrade. Same-name invoices from another supplier or calendar year are permitted. Repeated-line price flags now compare with prices from before the purchase. Existing unrelated test scenarios now use distinct supplier invoice numbers; the assertions on their original behavior remain.
- Supplier-search integration notice requested under WP07-B4: an edit replaces purchase lines with new lines/new batches, leaving original batches at zero stock. Current replacement batches still join to their purchase and supplier normally. Old zero-stock batches no longer have a current `PurchaseLine` link, so `item_batches(..., in_stock_only=False)` can show an empty supplier for those old batches. Abhay's search service was not edited here; please account for this when reviewing historical/empty-batch display.
- Added 35 B2/review/migration cases across `test_changes.py`, `test_review_fixes.py` and `test_changes_migration.py`. All 842 tests pass, including 117 targeted purchase/migration checks; lint, formatting and whitespace checks pass. An expected SQLAlchemy warning notes that SQLite cannot reflect the expression index; direct database tests verify its uniqueness protection. The full suite includes the incoming billing search/printing changes present in Aby's workspace.
- Moved the WP06-B1 service paragraph out of CLAUDE.md's Git workflow section. Shared API notes in AGENTS.md and CLAUDE.md are updated together. WP06-B2 remains unchecked pending CI, review and merge. Aby's workspace currently has a separate pending merge; it has not been completed automatically as part of these code edits.
- Before this branch's commit/push, `develop` advanced to `7db6498` and added `wp09_releases`. The tested working tree contains the pending merge through `e556e53`, with `wp06_purchase_changes` currently following `wp06_purchase`. Before merging this PR, integrate the newer `develop`, point the unmerged B2 migration at the latest head (currently `wp09_releases`), and rerun migration/full-suite checks. No new merge with `7db6498` was started during the commit/push request.

### 2026-12-13, from Aby: WP06-B2 migration blocks validation

- Please answer B14 about the new `purchase_headers.is_cancelled` migration, and B13 about purchase entry-date changes. The schema/model guard was run and fails solely because that column has no migration yet. No new migration has been created, and the unfinished application changes must not be committed with a failing schema check.
- This commit contains documentation only; draft application changes and draft integration tests remain local. Once migration coordination is settled, add the migration, run the purchase and migration checks plus the full required suite, fix any failures, and then commit the implementation. WP06-B2 remains unchecked.

### 2026-12-13, from Aby: WP06-B2 draft; migration notice and date policy pending

- Branch `wp/06-purchase-changes` starts from `develop` at `f7c6341` after purchase entry merged through PR #96. The draft adds edit-request reconstruction from line snapshots, stock reversal/reposting, cancellation, retained document numbers, active-purchase search and the price behavior Aby chose above. Existing tax rates are retained for identified old lines unless their product or selected tax code changes.
- Please answer B13 about entry-date/financial-year changes. That part is deliberately unavailable in the draft, rather than choosing a rule without agreement.
- A new migration will add `purchase_headers.is_cancelled`. Aby has been asked to confirm that he told you before edits to `alembic/versions/`; that confirmation is still pending. No B2 migration has been created yet. The draft model/service depend on that migration, so they are not ready to commit or use yet.
- Draft tests are in `tests/core/purchase/test_changes.py`; integration and migration validation await the migration. The 37 existing calculator tests and lint pass. WP06-B2 remains unfinished and unchecked. This entry does not mark a shared-file announcement as delivered.

### 2026-12-13, from Aby: WP06-B1 purchase entry implemented for review

- Branch `wp/06-purchase-entry`, based on `develop` at `1b85fcf`, follows your B12 implementation go-ahead. Adds `pharmacy/db/models/purchase.py` (`Purchase`, `PurchaseLine`), registers it in `models/__init__.py`, and adds autogenerated/reviewed migration `wp06_purchase` after `wp04_offers`. Generation and migration tests used temporary databases, not shop data. There is one migration head; no merged migration changed.
- `services/purchase/entry.py` supplies `PurchaseItem`, `PurchaseRequest`, `suggested_tax_mode`, `preview_purchase`, `save_purchase`, `purchase_for_id` and `search_purchases`. `calculator.py` holds `TaxMode`, `DiscountKind`, `LineInput`, `calculate_line` and `calculate_purchase`. Requests accept a supplier, invoice number/date, entry date, line-specific tax codes, four prices, paid/free quantities, percentage or fixed line discounts, invoice tax mode, optional other charges and the supplier's invoice total. A missing tax-code selection uses the product's code; missing tax mode uses your GSTIN suggestion, with explicit override supported.
- Calculation follows B12: tax-exclusive rates, line discounts before GST, half-up rounding of each discount/tax component to 2 decimals, paise retained, other charges after tax and a separately stored signed adjustment to the supplier total. Differences greater than Rs 1.00 are refused. `MAX_ROUNDING_ADJUSTMENT` keeps that provisional accountant limit in one place; tax-exclusive rates are marked provisional pending shop confirmation. Your exact CGST/SGST and IGST worked examples pass.
- Aby explicitly chose a separate yearly purchase counter on 2026-12-13. `CounterName.PURCHASE` uses existing transactional numbering with the entry date's financial year, unique `(financial_year, number)` and stock references such as `2026/1`. Review this added series with the purchase implementation. `AGENTS.md` and `CLAUDE.md` document the new API together; no existing counter series changes.
- A save reserves the number before reading prices, creates one batch per line (even for repeated batch numbers), posts paid plus free stock only through `post`, updates latest prices through `set_latest_prices`, and logs before committing. Any error rolls back the header, lines, batches, stock/history, latest prices, number and activity. Preview issues no number and changes no document, stock or prices. Price-change flags are captured before updating the product, including repeated lines and prices changed by another purchase.
- Historical lines keep product/batch foreign keys, batch number, expiry, all four prices, selected tax code/rates and calculated amounts. They do not copy product code or company; those follow the product link. Tests edit a batch and tax rate and transfer a product after saving, then compare every persisted line/header column with the original snapshots.
- Validation: 77 new purchase cases pass, existing numbering tests include the new series, and all 799 full-suite tests pass. `ruff check .`, `ruff format --check .`, `git diff --check`, one-head/schema-match and downgrade/upgrade checks pass. Coverage includes both examples/tax modes, override/default selection, discounts, signed Rs 1.00 boundaries, charges, bad inputs, missing records, multi-product posting/rollback, logging failures, yearly numbering, separate batches, free-only stock and supplier deletion protection.
- WP06-B2 edit/cancel, returns, supplier payments and the purchase screen remain their separate tasks. No decision is made here about the WP06-B5 payment-entry report you asked about; it remains to be agreed with Aby when that task starts. GitHub CI, review and merge remain pending.

### 2026-12-13, from Aby: please answer B12 before purchase implementation

- Aby supports user entry of the supplier-invoice tax mode, GST rate, purchase rates, percentage/fixed discounts and invoice total, with discounts before GST, a displayed total difference and a separate permitted rounding adjustment. His proposal and Rs 10,000.00 example are recorded under B12. Please review and answer the explicit questions on tax-inclusive rates, discount scope/order, rounding points/final precision and mismatch controls. B8's calculation questions remain open until those answers are agreed. No purchase code has been added or changed.

### 2026-12-13, from Aby: WP04-B4 free offers implemented

- Branch `wp/04-offers`, based on `develop` at `d5ad3ee`. Your B9 clearance covers the shared edits: `pharmacy/db/models/masters.py` adds `FreeOffer`, and the new autogenerated/reviewed migration `wp04_offers` follows your now-merged `wp09_cheques`. The migration was generated against a temporary database. There is one migration head; no merged migration or shared fixture was edited. `masters` is already registered, so `models/__init__.py` needs no change.
- `pharmacy/services/masters/offers.py`: `OfferDetails(product_id, qualifying_quantity, free_quantity, starts_on, ends_on)`, `create_offer`, `update_offer`, `delete_offer`, `search_offers` and `offers_for_product(session, product_id, on_date)`. Each write and activity entry commits or rolls back together. The model links the product by ID; `offer.company` uses that product's company rather than storing a second company link.
- Quantities must be positive whole numbers. Dates are inclusive, including a one-day offer. Lookup returns all overlapping matches in start-date/ID order, without choosing, combining or automatically applying offers to billing. The master search includes past/future offers and matches product code/name. Used offers and products referenced by offers cannot be deleted. Screens remain WP04-F1.
- `tests/core/masters/test_offers.py` adds 35 cases for persisted CRUD/company access, lookup boundaries, one-day/empty/overlapping offers, product isolation, validation, missing records, deletion protection, database constraints and rollback when activity logging fails. All 717 full-suite tests passed, as did `ruff check .`, `ruff format --check .` and `git diff --check`. GitHub CI, review and merge remain pending.

### 2026-12-13, from Aby: help needed with D13 legacy source

- Please answer B11 and help Aby obtain and set up the read-only legacy source reference. Aby confirms he has no copy. Exclude `.MDB` files and client data; do not commit legacy files to Git. No reference files have been copied or changed.

### 2026-12-13, from Aby: D7 approved; Aby's D5 agreement recorded

- Aby approved D7: a PyInstaller bundle wrapped with Inno Setup. The answer is recorded in `DECISIONS.md`; this does not resolve the separate D11 licence check or authorize package changes.
- Aby also approved D5: retain the latest 12 Google Drive backups, configurable in Settings. Please confirm under B10 so the joint decision can be closed. No backup or installer code changed.

### 2026-12-13, from Aby: WP07-T1 golden bill tests ready for review

- Branch `wp/07-golden-bills`: new `tests/core/billing/test_golden_bills.py` replays all 20 anonymised bills through `calculate_bill()`, covering all 39 lines. The CSV fixtures and application code are unchanged.
- The CSVs supply inputs, net amounts and rounding; fixed expected line amounts were calculated separately from BR-03/D17. Tests compare gross, line discount, taxable, CGST, SGST, tax and total on each line, plus zero item/bill discounts, bill aggregates, original rounding and original net amounts. A coverage case checks that no bill or line is omitted or duplicated.
- Includes the fixture's 5%, 12% and 18% GST, 15% discounts, free lines and positive/negative rounding. Existing calculator unit tests cover separate item discounts, bill discounts and other synthetic boundaries; these replays do not claim those are legacy examples.
- Local validation: all 21 new cases and all 668 full-suite cases passed; `ruff check .` and `ruff format --check .` passed. Temporary in-memory faults (ignored line discounts, charged free lines, omitted SGST and half-even whole-rupee rounding) were each caught by the new replays. No faults were written to application files.
- GitHub CI, review and merge remain pending. Please review the fixed expectations and use these results for your WP07-B1 completion condition; Aby has not ticked your task or WP07-T1.

### 2026-12-12, from Aby: WP06-B1 implementation approved; prerequisites pending

- [ ] **Please answer B8 above:** purchase entry needs your supplier model/API and an agreed migration base, plus purchase tax/rounding rules including IGST selection.
- Aby must announce the new `alembic/versions/` migration edits in chat before they begin (AGENTS.md section 3). No purchase model, migration or service has been added, and WP06-B1 remains open and assigned to Aby.

### 2026-12-12, from Aby: WP04-B3 route services and bill name correction

- Branch `wp/04-routes`: new `pharmacy/services/masters/routes.py` reuses existing route create/search and `CodeNameMaster`, and adds next-code, update, delete and `move_customers_to_route(session, user, from_route_id, to_route_id) -> int`. A move changes only matching customers' route IDs and logs in the same transaction. Saved bills keep their own routes.
- New `pharmacy/services/masters/customer_change.py`: `rename_customer_on_bill(session, user, bill_id, new_name)` corrects only the saved bill's printed name. It uses billing's existing `_changeable` and `_copy_to_audit` helpers: cancelled bills and paid/part-paid credit bills are refused; cash bills use the existing cash exception. The old header and lines are audited before changing the name. Customer links/master details, bill lines, totals, receipts, numbering and stock are unchanged. Please coordinate any future changes to these internal billing helpers with this caller.
- No model, migration, shared fixture or WP04-B2 service file changed. New tests are `tests/core/masters/test_routes.py` and `tests/core/billing/test_customer_change.py`; all 25 targeted cases pass, including persisted field comparisons, audit snapshots, paid/cancelled restrictions, deletion protection, empty/same-route moves and rollback when logging fails. Full local suite: 647 passed; `ruff check .` and `ruff format --check .` passed. CI, review and merge remain pending. Aby requested preserving his local tracker edit; a WP04-B3 progress note was added at his request without restoring or ticking the task entry.

### 2026-12-12, from Aby: WP04-B4 offer rules and shared-file coordination

- Aby approved implementation of WP04-B4 with positive whole-number qualifying and free quantities, inclusive start/end dates, and lookup returning all matching offers when validity periods overlap. Lookup will not choose or combine overlapping offers automatically.
- Planned changes: add the offer model in `pharmacy/db/models/masters.py`, add a new migration in `alembic/versions/`, implement `pharmacy/services/masters/offers.py`, and add service tests using the migrated database fixtures.
- [x] **Aby: tell Abhay in chat before the shared model and migration edits.** Coordination completed through B9: Abhay confirmed on 2026-12-13 that the files are free and identified the migration base. The implementation above follows the subsequently merged `wp09_cheques` migration.
- Coordinate the current migration head with Abhay's WP04-B2 work so there is one migration chain. No offer model or migration has been added yet.

### 2026-12-12, from Aby: request to take over WP04-B1 and WP04-B2

- [x] (2026-12-12) **Please answer B7 above:** Aby asks you to finish WP04-B1 and WP04-B2 and confirm ownership of any separate opening-balance task. This supersedes Aby's earlier intention to implement these tasks after clarification, subject to your acceptance.
- Tracker ownership remains Aby until you accept. Aby will wait for your reply before further implementation on these tasks.

### 2026-12-12, from Aby: please answer B6 before WP04-B2 implementation

- [x] (2026-12-12) **Abhay: please answer B6 above with the date.** Confirm supplier phone fields and legacy KGST/CST/interstate fields, the meaning of salesman `Place`, and bank fields, lengths and duplicate rules.
- Aby has approved implementation once your answer is recorded. WP04-B2 code changes are waiting for that answer; B5's shared-file clearance is already recorded.

### 2026-12-12, from Aby: answer opening-balance questions before WP04-B1 changes

- [x] (2026-12-12) **Please answer B1-B4 in the Questions and answers section above**, on each Answer line with the date. Confirm task ownership and IDs, whether entries are totals or individual unpaid invoices, the shared balance/receipt/report interface, and the rules for duplicates, advances, corrections and permissions.
- [x] (2026-12-12, see the B7 answer; the new task ID is still open) **Please resolve the WP04-B1 scope with Aby.** `docs/TRACKER.md` includes balances in WP04-B1, while the customer identity service leaves accounting balances to document services. If opening balances become a separate task, agree and record the tracker change together.
- Aby has approved proceeding after these decisions are recorded. Until then, Aby will not edit WP04-B1 code or add an opening-balance model or migration.

### 2026-12-12, from Aby: WP05-T1 golden stock tests

- New `tests/core/stock/test_golden_stock.py`: 17 cases, comprising five historical product replays (all 19 fixture batches and 24 sale lines), ten hand-worked FIFO/posting scenarios, and two atomic rollback cases. The CSV fixtures are unchanged.
- Review the independent arithmetic in `docs/STOCK_GOLDEN_CASES.md`. Historical replays only receive stock when its entry date is reached and verify each recorded sale's batch allocation and closing quantities. Additional scenarios start with all fixture receipts and no sales; they are derived cases, not extra historical bills.
- Batch insertion is reversed to check entry-date FIFO. Repeated batch numbers remain separate records. Paid/free allocations, allocation without stock changes, persisted stock/history and cross-product rollback are checked through services and fresh sessions; `check_stock()` verifies batch/product/history agreement. No application code or shared fixture changed.
- Completed 2026-12-12: all 17 targeted tests passed, and PR #62 merged into `develop` (`4cfd159`). Aby confirmed GitHub CI passed and Abhay approved. WP05-T1 is now ticked in the tracker. Please update WP05-B2's golden-test completion condition as appropriate; Aby has not ticked Abhay's task.
- Full local validation: 587 tests passed; `ruff check .`, `ruff format --check .` and `git diff --check` passed.

### 2026-12-12, from Aby: WP04-B2 waiting for shared-file readiness

- [ ] **Please answer B5 above.** Review the planned shared-file edits and finish or coordinate overlapping changes before Aby starts.
- [ ] **When ready, notify Aby and record the reply under B5**, including any branch/commit to pull and the migration head. Aby has asked to wait for your confirmation before editing WP04-B2 code.
- **Status:** coordination request only. No WP04-B2 code or migration has been added, and the task remains assigned to Aby.

### 2026-12-12, from Aby: WP04-B1 customer identity and lookup prerequisites

- Aby reports Abhay approved the shared model/migration edits. Aby also approved including basic route, salesman and doctor tables and create/search functions as customer prerequisites. Their full WP04-B2/B3 tasks remain open.
- Migration `wp04_customers` follows `wp03_stores`: adds `Customer`, `Route`, `Salesman` and `Doctor` in `pharmacy/db/models/masters.py`. Customer links are nullable foreign keys to record IDs, not copied codes. Pull before adding another migration. Migration generation used a temporary database.
- `pharmacy/services/masters/customers.py`: `CustomerDetails`, `next_customer_code`, `create_customer`, `update_customer`, `delete_customer`, `search_customers`, `customer_for_code`, `customer_warnings`. Code is fixed after creation; searches are by code/name and sorted by name/code. Saves/deletes and their activity entries commit or roll back together. Contact details and credit limits are not included in activity entries.
- Details include three address lines, place, area, pincode, phone, email, both 25-character drug licence fields, GSTIN, CST/KGST numbers, credit limit in Decimal rupees, release flag, and optional route/salesman/doctor links. `customer_warnings(customer)` returns a warning when trimmed GSTIN length is not 15; saving is allowed even for overlong values. Billing must apply its cess setting separately; no KFC calculation or credit/release block was added.
- `pharmacy/services/masters/parties.py` supplies basic create/search functions for the lookup tables. Shared `CodeNameMaster` accepts configurable field lengths; the existing category/content/store defaults are unchanged. Route/salesman code/name lengths follow the legacy schema (10/50); doctor uses the same basic lookup shape pending its full task.
- Opening balances, outstanding/ledger calculations, route moves, full lookup-master CRUD, and screens are not implemented here. Opening-balance questions B1-B4 above still need agreement; no duplicate editable balance column was introduced. WP04-B1 remains open until these balance requirements and CI/review are resolved.
- Branch: `wp/04-customers`. Tests cover persisted details, warning-only GSTIN saves, duplicate codes, invalid updates, links, safe deletion, logging rollback, and lookup validation/references. GitHub CI and PR review are pending.
- Local validation: all 545 tests passed, including 44 new customer/lookup cases and migration upgrade/downgrade/schema checks. `ruff check .` and `ruff format --check .` passed.

### 2026-12-12, from Aby: WP03-B4 store master and product-list data

- Aby confirmed that Abhay knows about the shared model/migration edits. Aby approved following the category/content pattern: required unique code (up to 5 characters), required name (up to 40), trimmed uppercase text, fixed code after creation, and no deletion while referenced.
- New `Store` model in `pharmacy/db/models/masters.py` and migration `wp03_stores`, after `wp02_counters`. Migration generation and testing use temporary databases, not shop data. Pull before creating another migration.
- `pharmacy/services/masters/stores.py`: `next_store_code`, `create_store`, `update_store`, `delete_store`, `search_stores`. Uses the existing `CodeNameMaster` helper; store writes and their activity entries commit or roll back together.
- `pharmacy/services/masters/product_list.py`: `product_list(session)` returns detached `ProductListRow` values, sorted by product name then code, with product code/name, company code/name, packing, MRP, purchase rate, sales rate and PTR. Amounts remain Decimal rupees. This is current master data, not historical bill data.
- Tests cover store validation, persistence, duplicate codes, search, deletion protection, activity logging and rollback; product-list tests cover ordering, company columns and prices. Store screens, print rendering and stock transfers between stores are outside this task.
- Branch: `wp/03-stores-product-list`. GitHub CI and Abhay's review/merge are pending.
- Local validation: 18 new tests; full suite 501 passed. `ruff check .`, `ruff format --check .`, single migration head, schema comparison and downgrade/upgrade tests all passed.

### 2026-12-12, from Aby: WP02-B1 A4-only validation

- Implemented your printer-mode review request in `pharmacy/services/settings.py`, following D9. Aby confirmed proceeding with A4 only; no further approval question was added.
- Saving `a4` or ` A4 ` stores `A4`. Unsupported text raises `InvalidInput("Only A4 printing is supported.")`, including when an unsupported value is read from existing settings. A rejected batch update preserves existing settings and creates no activity entry.
- Added tests in `tests/core/test_settings.py`. This change validates the backend setting; print layouts and Windows printing are separate work.
- Local validation: all 449 tests passed; `ruff check .` and `ruff format --check .` passed. Branch: `wp/02-printer-validation`. GitHub CI and PR review are pending.

### 2026-12-12, from Aby: opening customer/supplier balances proposal (review requested)

- [ ] **Please review questions B1-B4 above.** Aby is willing to implement opening customer and supplier balances. Opening stock is proposed for Abhay because it uses his stock services; that ownership is not assumed without agreement.
- [ ] **Proposed implementation after agreement:** new model/migration where needed, backend validation and save services, activity logging in the same transaction, and tests for opening totals, settlement, duplicate handling, corrections and rollback. Amounts use the existing Decimal rupee helpers. Opening entries must not be recorded as new sales/purchases or change stock.
- [ ] **Review and changes welcome:** Aby asks Abhay to review the eventual implementation and make or propose changes on the agreed task branch, coordinating shared files first. Agree the balance/payment interfaces before coding; record the final rules in `docs/DECISIONS.md` and add jointly agreed tasks to `docs/TRACKER.md`.
- [ ] **Current state:** proposal only. No opening-balance production code, database migration or real opening data has been created. The existing security-tests branch contains this coordination note; implementation will use a fresh task branch after agreement.

### 2026-12-12, from Aby: WP01-T1 additional security tests (awaiting CI and review)

- [x] (reviewed 2026-12-12) **Review `tests/core/security/test_security_flows.py`.** Adds 16 test cases for failed-login counts and locks across fresh sessions, persisted successful-login resets, locked-user screen access (including administrators), locked/inactive administrator restrictions, first-admin validation and retry, rollback when activity logging fails, revoked permissions, and deleted-user references. Existing services and security fixtures are reused; no production code was changed.
- [x] (verified 2026-12-12) **WP01-T1 CI and review:** CI passed on PR #43, the tests were merged, and Abhay approved them. WP01-T1 is ticked in the tracker. The existing first-administrator helper was tested rather than rebuilt.

### 2026-12-12, from Aby: WP02-B2 numbering rules (developer agreement recorded)

Final developer agreement is recorded in D19. Earlier replies below are preserved as history. Client/accountant confirmation remains pending.

- [x] (agreed 2026-12-12) **Starting number:** each new document series starts at 1.
- [x] (agreed 2026-12-12) **Continue after restart:** the next number follows the last successfully saved number, even after closing and reopening the app.
- [x] (agreed 2026-12-12) **Financial years:** restart each series at 1 every 1 April. This replaces Aby's earlier proposal to continue across financial years.
- [x] (agreed 2026-12-12) **Display format:** show plain numbers, such as 101, without prefixes or leading zeros.
- [x] (agreed 2026-12-12) **Cancellation:** retain a cancelled committed document's number and never reuse it.
- [x] (agreed 2026-12-12, D19) **Counter series:** cash and credit bills share one bill counter. Receipt, credit note, debit note, claim, payment, supplier debit note, return, excess and shortage each have their own series.

Developer agreement is recorded in `docs/DECISIONS.md` (D19). The replies below show how the agreement was reached.

**Abhay's reply (2026-12-12):** yes to all, except two points.

- **Starting number, continue after restart, plain numbers, cancellation:** agreed.
- **Financial years: not agreed.** Restart each series at 1 every 1 April, as the old program does (its bill 1 is dated 1 April 2026).
- **Separate counters: not agreed for bills.** Cash and credit bills share one series, as in the old program, so that two bills never have the same number in one year. Receipts, credit notes and the other documents each have their own series, as you wrote.

The two changed points should also be confirmed with the client or their accountant. When you agree, record the final rules in `docs/DECISIONS.md`, and check FR-SET-02 and FR-BIL-05 in the SRS, which speak of separate cash and credit counters.

**Aby's earlier reply (2026-12-12; superseded by D19):**

- **Financial years:** I agree with Abhay: restart every series at 1 on 1 April. Within a financial year, continue after app restarts.
- **Cash and credit bills:** I choose separate counters (option A): cash bills 1, 2, 3... and credit bills 1, 2, 3.... This differs from Abhay's shared-series proposal and still needs agreement with him and confirmation with the client or accountant.
- **Other rules:** start at 1, display plain numbers, keep separate document series, and never reuse cancelled document numbers.
- **Status:** do not treat the cash/credit series decision as jointly agreed or implement it until the disagreement is resolved. When numbering restarts yearly, identify a bill by its financial year, bill type and number.

**Aby's final numbering reply (2026-12-12):** I now agree with Abhay: cash and credit share one bill series, restarting at 1 each 1 April. Keep all other document types in separate series, display plain numbers, preserve numbering after app restarts within the financial year, and never reuse cancelled committed numbers. D19 records the developer agreement; client/accountant confirmation is still pending.

### 2026-12-12, from Aby: WP02-B1 settings (awaiting review)

- [x] (reviewed 2026-12-12) **Review the settings backend and migration `wp02_settings`**, on top of `wp05_stock_movements`. `get_text`, `get_int`, `get_bool`, and `get_path` in `pharmacy/services/settings.py` provide defaults without inserting rows. `update_settings(session, user, values)` saves settings and an activity record atomically. Bank/state/logo fields from your bill review are included. The log records keys only, not bank details.
- [ ] **Folder memory (D18):** `save_data_folder(Path(...))` creates the chosen folder and atomically saves its path to the user's `config.json`; `load_data_folder()` returns None on first run and reports damaged files. `suggest_data_folder()` checks the development override first, then this file, then D8's suggestion. No real configuration or database was created during tests.
- [ ] **For WP02-F1:** use a folder dialog before opening a database, call `save_data_folder()` after a confirmed choice, then open/migrate `billing.db` using the existing database helpers. Settings getters report the currently open database location; they cannot move it. Changing a live database's location requires closing it and a deliberate data relocation workflow. The settings screen and that relocation workflow are not part of this backend task.

### 2026-12-11, from Aby: WP02-B3 rupee helpers (reviewed)

- [x] (done 2026-12-11) **Review `pharmacy/common/money.py` and its tests.** `to_rupees(value)` and `round_rupees(value)` accept text, integer rupees, or `Decimal` and return `Decimal` rupees rounded half-up to two decimals. For example, `"1235.14"` stays `Decimal("1235.14")`; there is no paise conversion. Floats, booleans, invalid text and non-finite numbers raise `InvalidInput`.
- [x] (read 2026-12-11) **Percentage interface:** `percentage(amount, rate)` returns the percentage amount in rupees, rounded once at the end. `percentage("200", "5")` returns `Decimal("10.00")`. Inputs are not rounded before multiplication. Call it only where a rounded result is required; D17 (line versus bill tax rounding) remains open.
