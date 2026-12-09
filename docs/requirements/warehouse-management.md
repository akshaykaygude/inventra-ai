# Warehouse management requirements

Admins manage multiple warehouse addresses and a hierarchy of storage locations.
Each warehouse has storage zones, and each zone has storage bins. UUIDs identify
records internally. Warehouse codes are globally unique, zone codes are unique
within a warehouse, and bin codes are unique within a zone. Codes use uppercase
ASCII letters, digits, periods, underscores, and hyphens. A bin's location is
derived as `WAREHOUSE_CODE/ZONE_CODE/BIN_CODE`.

Warehouse addresses use ISO 3166-1 alpha-2 country codes. Postal codes are text.
Coordinates are optional, must appear together, and use up to six decimal places.
Zones can classify general, ambient, refrigerated, frozen, quarantine, damaged,
or returns storage. Refrigerated and frozen zones require explicit bounds.
When provided, both Celsius bounds must be finite, at or above absolute zero,
and in ascending order with at most two decimal places. These values specify
configured requirements. They provide no measurement or compliance evidence.

Active locations require active ancestors. Deactivate bins before zones, and
zones before warehouses. Activation proceeds in reverse order. Status changes
are idempotent. Codes remain reserved after deactivation and inactive locations
remain readable. Codes and parents are immutable. Future inventory workflows
must block deactivation when stock or pending stock operations exist.

Lists support case-insensitive literal search, filters, and bounded pagination.
Nested listings stay scoped to their parent. Warehouse master data contains no
quantities, movements, batch numbers, expiry dates, or sensor readings.
