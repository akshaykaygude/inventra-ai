# Purchase and sales management

Active Admins maintain a minimal customer master and create supplier purchase
orders and customer sales orders. Draft orders and items can change. Confirmation
requires valid active parties, products and warehouse, valid supplier mappings
and minimum purchase quantities where applicable, and at least one item.
Confirmation captures current units and source prices unless an Admin supplied
an explicit price override. Currency must match each line's source currency.
Amounts use Decimal. Line extensions round half up to two decimal places and
order totals sum those extensions. GSTIN checks are structural.

Draft creation and confirmation leave stock unchanged. An order can be
cancelled before any delivery or dispatch. A partially completed order can be
closed with a reason to cancel the remainder. Completed, cancelled, and closed
orders are terminal. Order history is append-only.

Posted goods receipts can split a purchase item over multiple deliveries, batches
and bins in the order warehouse. Existing batches can be used, or the receipt
can register a new batch with supplied dates. Sales dispatches use the existing
FEFO or receipt-based FIFO stock engine and capture actual batch and bin
movements. One database transaction covers the entire receipt or dispatch,
including stock, ledger, provenance, cumulative quantities and order events.
The Admin and operation scope the request idempotency key. Replays return the
posted result. A reused key with a different payload returns a conflict.

Reports show order demand, outstanding quantities, fulfillment, purchase
lead times and delivery timeliness. Quantities are grouped by product and unit,
and monetary values by currency. Customer records are limited to business
contact information. Payments, invoices, tax calculation, reservations,
returns, backorders, financial accounting and automatic procurement are out of
scope.
