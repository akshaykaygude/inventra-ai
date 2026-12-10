# Supplier management

Admins maintain a supplier master with a permanent uppercase code, trading and
business names, contact information, website, address, country, tax identifiers
and payment terms in calendar days. Phone numbers and postal codes are text.
GSTIN is optional for Indian suppliers. Branches can share one GSTIN. The API
checks its structure only. Procurement teams own licensing, registration and
supplier qualification checks outside Inventra AI.

A supplier can have several contacts, each with an email or phone. Only one
active contact can be primary. Products can have several suppliers and each
supplier can offer several products. A mapping records the supplier's SKU,
purchase price and currency, lead time in calendar days, and minimum order
quantity in the catalog product's unit. Countable units require whole
quantities. A product can have one active preferred supplier. Supplier prices
are independent of the catalog cost price. Price filters compare stored amounts
without currency conversion.

Pharma teams can record distributors, manufacturers and branch offices
separately and maintain sourcing terms per product. E-commerce teams can record
alternate sources and supplier-specific SKUs and lead times. Preferred status
is an Admin selection. Purchase orders, payments, stock receipts and supplier
performance predictions are outside this scope.

Activate parents before activating relationships. Deactivate contacts and
product mappings before deactivating a supplier. Deactivate mappings before
deactivating a product. Deactivation clears primary or preferred status.
Records remain available for lookup. Admin-only listings support search, filters,
sorting and pagination.
