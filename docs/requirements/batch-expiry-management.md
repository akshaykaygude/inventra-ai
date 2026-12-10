# Batch and expiry management

A batch identifies a product lot and can retain a supplier-product mapping and
supplier batch number for traceability. Batch numbers are unique per product.
Trim surrounding whitespace and uppercase ASCII letters in the internal batch
number. Preserve embedded characters, Unicode characters and leading zeros.
Supplier batch numbers retain their case. Registration requires an active
product and, when supplied, an active mapping for that product. Historical
references survive supplier and mapping deactivation. Record only supplied
manufacturing and expiry dates. Products configured for expiry tracking require
an expiry date. Historical expired batches can be registered.

A batch starts ACTIVE. ACTIVE batches can be quarantined, recalled, or archived.
QUARANTINED batches can be released to ACTIVE, recalled, or archived. Recall
and archive are terminal. Every action requires an Admin and a reason. Release
requires an active product and an expiry date that has not passed when a date
is present. Resolve ACTIVE batches before deactivating a product. Enabling
expiry tracking requires expiry dates on all existing batches for that product.
Use the dedicated correction action and a reason to change an expiry date on a
nonterminal batch. Creation, transitions and corrections append audit events in
the same transaction as the batch write.

Expiry uses date-only arithmetic in the configured business timezone, default
Asia/Kolkata. Calculate days remaining by subtracting the reference date from
the expiry date. The expiry date is included in the prototype's recorded validity
period. Product-specific thresholds override the global policy, which overrides
the 90-day near and 30-day critical application defaults. These thresholds are
configurable business defaults. Historical reference dates recalculate expiry
using current records and policies.

FEFO orders ACTIVE batches of an active product by expiry date, manufacturing
date (missing dates last), creation time and UUID. Only batches with an expiry
date on or after the reference date qualify. Batch master data remains separate
from stock quantities and physical locations. FEFO candidates represent ordering
only. Stock availability, allocation, reservation and dispatch are outside scope.

Admin-only reports provide mutually exclusive expiry counts across all current
batch records, including inactive product and terminal batch records. Reports
and listings support scoped filters, literal search and pagination. The rules
are deterministic and provide no pharmaceutical safety certification, dispensing
or sales authorization.
