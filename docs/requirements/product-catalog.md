# Product and category requirements

The Admin-only catalog describes pharmaceutical and e-commerce products.
Categories group products. Each product belongs to one category and has a
unique SKU, name, unit of measure, and cost and selling prices. Description,
brand, and barcode are optional. The catalog records whether a product needs
expiry tracking. Stock quantities, batches, and expiry dates belong in future
inventory records. The catalog makes no regulatory compliance claims.

- Category names are trimmed, nonblank, and unique without regard to case.
- SKUs are trimmed and uppercased. They support ASCII letters, digits, periods,
  underscores and hyphens, starting with a letter or digit.
- Barcodes have 1–100 ASCII digits. Leading zeros are significant. Multiple
  products can omit barcodes.
- Supported units are `each`, `box`, `pack`, `strip`, `bottle`, `vial`,
  `tablet`, `capsule`, `g`, `kg`, `ml`, and `l`.
- Supported currencies are INR, USD, EUR, and GBP. The default is INR.
  Prices use decimal strings or whole-number JSON inputs, and responses use
  decimal strings with two places. Prices allow 12 integer digits and two
  fractional digits. Both can be zero. Selling below cost is permitted.
  Price filters and sorting compare stored amounts without currency conversion.
- Active products require an active category. A category can be deactivated
  after its active products are moved or deactivated. Inactive products can
  be stored under inactive categories. Codes and names stay reserved after
  deactivation. Activate and deactivate operations are idempotent.
- PATCH preserves omitted fields. Explicit null clears optional text or
  barcode fields and is invalid for required values. IDs and timestamps
  are managed by the server.
- Listings include active and inactive records by default. Search uses
  case-insensitive literal substrings. Pages contain at most 100 rows.
