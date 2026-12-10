# Inventory and stock transaction management

Admins record physical quantities per product, optional batch, and storage bin.
Expiry-tracked products require a batch. All quantities use the product unit,
with three decimal places for g, kg, ml and l and whole quantities for other
units. Physical stock includes blocked, expired and restricted stock and does
not guarantee pharmaceutical safety.

Receipts increase stock. Issues remove normally eligible stock from an explicit
bin and batch or automatically allocate from one warehouse. Transfers preserve
product, batch and original receipt chronology between bins. Adjustments
reconcile documented discrepancies with a mandatory reason. Negative adjustments
may reconcile blocked physical stock. Controlled receipts accept quarantined
batches into quarantine zones. Controlled relocation may move blocked stock
into quarantine, returns or damaged zones without changing batch lifecycle.
Normal operations exclude these zones and exclude expired or blocked batches.
Storage temperature alone cannot establish pharmaceutical suitability.

Every post writes an immutable transaction and movement ledger with before and
after quantities. Transfers post equal OUT and IN quantities together. Positive
adjustments begin new receipt layers. Issues and negative adjustments consume
oldest receipt layers within each balance. FEFO orders batches for expiry-tracked
products. FIFO for other products follows original receipt time even after
transfers. Allocation previews are read-only and do not reserve inventory.

The acting Admin and operation scope idempotency keys. Equivalent successful
requests replay the original transaction. A conflicting payload returns 409.
Posting uses row locks in product, warehouse, zone, bin, balance and layer
order, sorting same-level location IDs. All posting effects roll back together.
Deactivation and archival guards preserve physical stock. Quarantine and recall
change eligibility immediately while preserving physical quantities.

Reports show physical and eligible stock, expiry exposure and manual reorder
thresholds, including configured products with zero stock. Totals are grouped
by product and unit. Purchase and sales orders, payments, reservations,
automated procurement, valuation and pharmaceutical dispensing or disposal
workflows are outside scope.
