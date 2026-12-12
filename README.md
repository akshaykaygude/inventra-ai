# Inventra AI

AI-Powered Inventory Management & Expiry Intelligence System.

For DEV-026 see [private Docker setup](docs/docker-setup-guide.md),
[deployment architecture](docs/deployment-architecture.md),
[MLOps and training](docs/mlops-architecture.md),
[release and recovery](docs/deployment-runbook.md) and
[verification scope](docs/project-final-report.md). This is a portfolio prototype.
Read the [outstanding acceptance items](docs/project-limitations.md) before use.

## Overview

Inventra AI is an intelligent inventory management platform designed for pharmaceutical and e-commerce industries.

## Implemented Backend

- Modular FastAPI application with a factory that accepts custom settings.
- Versioned health endpoint at `GET /api/v1/health`.
- PostgreSQL readiness endpoint at `GET /api/v1/health/ready`.
- Synchronous SQLAlchemy sessions and Alembic migrations for the Admin schema.
- Admin-only authentication with Argon2id passwords and signed bearer tokens.
- Admin-only product and category management with SKU and barcode lookup.
- Admin-only warehouse, storage zone, and storage bin management.
- Admin-only supplier, contact, and supplier-product management.
- Admin-only batch traceability, expiry policies, reporting, and FEFO ordering.
- Admin-only physical inventory, immutable stock posting, and reorder reporting.
- Admin-only customer, purchase order, goods receipt, sales order, and dispatch management.
- Validated application settings from environment variables and a local `.env` file.
- Swagger UI, ReDoc, and an OpenAPI schema.
- Automated tests for application startup, settings, and the health response.

## Planned Features

- Inventory and stock management
- Batch and expiry tracking
- Demand forecasting
- Expiry risk prediction
- Deep learning
- Generative AI
- RAG-based assistant
- Agentic AI
- Intelligent automation

## Planned Technology Stack

Python, FastAPI, PostgreSQL, Scikit-learn, PyTorch, LangChain, LangGraph, OpenAI, Docker and GitHub Actions.

## Project Structure

| Path | Description |
|---|---|
| `src/inventra_ai/main.py` | FastAPI application factory and Uvicorn entry point |
| `src/inventra_ai/api/v1/` | Versioned health, authentication, and catalog endpoints |
| `src/inventra_ai/api/auth.py` | Reusable Admin authorization dependencies |
| `src/inventra_ai/core/config.py` | Validated application settings |
| `src/inventra_ai/core/security.py` | Argon2id password hashing and JWT handling |
| `src/inventra_ai/db/` | SQLAlchemy base, engine, and sessions |
| `src/inventra_ai/models/`, `src/inventra_ai/services/` | Admin, catalog, warehouse, and supplier models and business operations |
| `src/inventra_ai/schemas/`, `src/inventra_ai/repositories/` | Catalog, warehouse, and supplier schemas and SQLAlchemy queries |
| `src/inventra_ai/cli/create_admin.py` | Interactive first-Admin initialization |
| `alembic.ini`, `migrations/` | Alembic configuration and schema migrations |
| `tests/` | Unit tests and PostgreSQL integration tests |
| `docs/` | Project documentation |
| `configs/` | Project configuration directory |
| `.env.example` | Sample local environment configuration |
| `pyproject.toml` | Dependencies, build metadata, and Ruff configuration |
| `.github/workflows/ci.yml` | GitHub Actions quality checks |

## Local Development on Windows

From the repository root, use Python 3.11 to create a virtual environment
and install the backend and development dependencies.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
```

Create a local configuration file if you need to change the defaults. Skip
the copy if you already have a `.env` file.

```powershell
Copy-Item .env.example .env
```

Edit `.env` in the repository root. Git ignores this file. PowerShell
environment variables override values in `.env`. For example, set
`$env:INVENTRA_DEBUG = 'true'` to enable debug mode for commands started from
that PowerShell session.

| Variable | Default |
|---|---|
| `INVENTRA_APP_NAME` | `Inventra AI` |
| `INVENTRA_APP_VERSION` | `0.1.0` |
| `INVENTRA_ENVIRONMENT` | `development` (also accepts `testing` or `production`) |
| `INVENTRA_DEBUG` | `false` |
| `INVENTRA_API_V1_PREFIX` | `/api/v1` |

Start Uvicorn from the repository root so the application can load `.env`.

```powershell
python -m uvicorn inventra_ai.main:app --host 127.0.0.1 --port 8000
```

| Endpoint | Default URL |
|---|---|
| Health | <http://127.0.0.1:8000/api/v1/health> |
| Database readiness | <http://127.0.0.1:8000/api/v1/health/ready> |
| Swagger UI | <http://127.0.0.1:8000/docs> |
| ReDoc | <http://127.0.0.1:8000/redoc> |
| OpenAPI schema | <http://127.0.0.1:8000/openapi.json> |

Liveness returns HTTP 200 and `{"status": "healthy"}` with or without a
database. Readiness runs `SELECT 1`. It returns HTTP 200 with
`{"status": "ready", "database": "connected"}` on success and HTTP 503 with
`{"status": "not_ready", "database": "unavailable"}` if the database is
unconfigured or unreachable.

## PostgreSQL Setup on Windows

Use an installed PostgreSQL server and its `psql.exe` client. CI uses
PostgreSQL 16. From PowerShell, run the client against your local instance,
adjusting the executable path and port for your installation.

```powershell
& 'C:\Program Files\PostgreSQL\16\bin\psql.exe' -h 127.0.0.1 -p 5432 -U postgres -d postgres
```

As a local administrator, run these commands if the dedicated roles and
databases do not already exist. The `\password` commands prompt interactively.

```sql
CREATE ROLE inventra_dev LOGIN;
\password inventra_dev
CREATE ROLE inventra_test LOGIN;
\password inventra_test
CREATE DATABASE inventra_ai OWNER inventra_dev;
CREATE DATABASE inventra_ai_test OWNER inventra_test;
```

Set `INVENTRA_DATABASE_URL` in your ignored `.env` using this URL format.
Replace the placeholder with your local password and percent-encode any
reserved URL characters in the username or password.

```dotenv
INVENTRA_DATABASE_URL=postgresql+psycopg://inventra_dev:REPLACE_ME@127.0.0.1:5432/inventra_ai
```

| Variable | Default |
|---|---|
| `INVENTRA_DATABASE_URL` | Unset |
| `INVENTRA_DATABASE_POOL_SIZE` | `5` persistent connections |
| `INVENTRA_DATABASE_MAX_OVERFLOW` | `5` extra connections |
| `INVENTRA_DATABASE_POOL_TIMEOUT` | `5` seconds to wait for a pooled connection |
| `INVENTRA_DATABASE_CONNECT_TIMEOUT` | `3` seconds for libpq to connect |

The app lifespan owns the synchronous engine and disposes it at shutdown.
The engine connects on demand and checks pooled connections before reuse.
Use `Depends(get_db)` in synchronous database-backed endpoints to receive
a request-scoped SQLAlchemy session. Write operations should commit
explicitly. The dependency rolls back on exceptions and closes the session
after use.

Run Alembic from the repository root with the development database URL set.
The migrations create the baseline, `admins`, and the product catalog.

```powershell
python -m alembic upgrade head
python -m alembic current
python -m alembic history
```

## Admin Authentication

The `admins` table stores a UUID primary key, a normalized and unique email,
full name, Argon2id password hash, active flag, and timezone-aware creation and
update timestamps. The bootstrap CLI creates the first account. Login verifies
the password and issues an HS256 access token. Protected requests verify the
token and reload the Admin from PostgreSQL. Use
`Depends(require_active_admin)` for every future business endpoint. Liveness
and readiness remain public.

### Configure JWT and initialize the first Admin

Generate a signing key for the current PowerShell session without printing
it. Use a securely stored key for consistent sessions across restarts.

```powershell
$env:INVENTRA_JWT_SECRET_KEY = python -c "import secrets; print(secrets.token_urlsafe(32))"
python -m alembic upgrade head
python -m inventra_ai.cli.create_admin
```

The CLI prompts for email, full name, and password confirmation. Choose a
password of 12 to 256 characters. Concurrent attempts are serialized and
the command refuses to create another account while any Admin exists.

| Variable | Default |
|---|---|
| `INVENTRA_JWT_SECRET_KEY` | Unset. Use unpadded base64url from at least 32 cryptographically random bytes. |
| `INVENTRA_JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | `30` (1–1440) |
| `INVENTRA_JWT_ISSUER` | `inventra-ai` |
| `INVENTRA_JWT_AUDIENCE` | `inventra-ai-admin` |

Use an ignored local `.env` or a secret manager for persisted configuration.
Restart the app after changing JWT settings. Authentication returns HTTP 503
when signing or database infrastructure is unavailable.

### Log in and call protected endpoints

Send a `POST /api/v1/auth/login` request with content type
`application/x-www-form-urlencoded`. Use the Admin email as `username`
and send `password` in the form body. The response contains `access_token`
and `token_type` (`bearer`). Send the token in the
`Authorization: Bearer <access-token>` header to `GET /api/v1/auth/me`.
The profile returns `id`, `email`, `full_name`, and `is_active`.

In [Swagger UI](http://127.0.0.1:8000/docs), select **Authorize**, enter the
Admin email in the username field and the password in the password field,
and then try `GET /api/v1/auth/me`. The token URL follows the configured
API prefix.

Invalid credentials, missing or invalid tokens, and deleted accounts receive
HTTP 401. An authenticated inactive account receives HTTP 403. Invalid
form submissions receive HTTP 422.

Access tokens remain valid until expiration unless the Admin is disabled or
removed. Rotating the signing key invalidates all existing tokens. Use HTTPS
and disable debug mode outside local development. Rate limiting, password
reset, MFA, and per-token revocation are required considerations before
production deployment. Refresh tokens and public registration are outside
the current scope.

## Product and Category Management

All catalog endpoints require an active Admin bearer token. Run
`python -m alembic upgrade head` before using them.

The `categories` table stores a UUID, case-insensitively unique name,
description, active flag, and timestamps. Each `products` row references one
category and stores a UUID, name, SKU, optional barcode, description, brand,
unit, cost and selling prices, currency, expiry tracking preference, active
flag, and timestamps. PostgreSQL enforces SKU and barcode uniqueness and
restricts deletion of referenced categories. [ER diagram](docs/product-catalog-erd.md)

SKUs are normalized to uppercase. Barcodes preserve leading zeros. Prices
use `NUMERIC(14,2)`. Send decimal strings or whole numbers. Responses contain
price strings with two decimal places. Selling below cost is supported.

An active product requires an active category, and categories with active
products cannot be deactivated. Activation and deactivation are idempotent.
PATCH preserves omitted fields and allows null only for optional values.
[Catalog requirements](docs/requirements/product-catalog.md)

| Method | Path under `/api/v1` | Operation |
|---|---|---|
| POST, GET | `/categories` | Create or list categories |
| GET, PATCH | `/categories/{category_id}` | Read or update a category |
| POST | `/categories/{category_id}/activate`, `/categories/{category_id}/deactivate` | Set category status |
| POST, GET | `/products` | Create or list products |
| GET, PATCH | `/products/{product_id}` | Read or update a product |
| GET | `/products/sku/{sku}`, `/products/barcode/{barcode}` | Find a product by code |
| POST | `/products/{product_id}/activate`, `/products/{product_id}/deactivate` | Set product status |

Example category and product bodies:

```json
{"name": "Pharmacy Supplies", "description": "Store catalog items"}
```

```json
{
  "category_id": "018fc700-28e7-7c2a-a6cb-81c061586920",
  "name": "Sample Item",
  "sku": "sample-001",
  "barcode": "0012345678",
  "unit_of_measure": "box",
  "cost_price": "125.00",
  "selling_price": "120.50",
  "currency": "INR",
  "requires_expiry_tracking": true
}
```

Use the UUID returned by category creation in the product body. Listings
return `items`, `total`, `page`, `page_size`, and `total_pages`. The default
page size is 20 and the maximum is 100.

- `GET /api/v1/categories?search=pharmacy&is_active=true&page=1&page_size=10`
- `GET /api/v1/products?search=sample&min_price=100.00&sort_by=selling_price&sort_order=desc&page=1`

Product searches include name, SKU, barcode and brand. Product filters also
include `category_id`, `brand`, `is_active`, `requires_expiry_tracking`, and
`max_price`. Sort fields are `name`, `sku`, `cost_price`, `selling_price`,
`created_at`, and `updated_at`. Price filters compare stored selling prices.
Currency conversion, hard deletion, stock quantities, batches, and actual
expiry dates are outside the catalog.

## Warehouse Management

Warehouses contain storage zones, and zones contain bins. Warehouses store
addresses, ISO country codes, postal codes, and optional paired coordinates.
Zones store their operational classification and optional Celsius bounds.
Bins can store aisle, rack, and shelf. All records store UUIDs, codes, names,
lifecycle status, and timestamps. [Warehouse ER diagram](docs/warehouse-erd.md)

Codes are uppercased and reserved within their scope, even after deactivation.
Codes and parents are immutable in this release. A bin response derives
`location_identifier` as `WAREHOUSE_CODE/ZONE_CODE/BIN_CODE`.
Deactivation proceeds from bin to zone to warehouse. Reactivation proceeds
from warehouse to zone to bin. Active children prevent parent deactivation.
Future inventory workflows must also check for stock and pending operations.

| Storage type | Meaning |
|---|---|
| GENERAL | General-purpose storage |
| AMBIENT | Storage classified for ambient conditions |
| REFRIGERATED | Refrigerated storage with configured bounds |
| FROZEN | Frozen storage with configured bounds |
| QUARANTINE | Stock set aside pending disposition |
| DAMAGED | Storage for damaged goods |
| RETURNS | Storage for returned goods |

Temperature bounds must appear together and are required for refrigerated
and frozen zones. The values describe configured requirements. Stock
tracking, temperature measurements, and regulatory certification are outside
this release. [Warehouse requirements](docs/requirements/warehouse-management.md)

Run `python -m alembic upgrade head` before using the endpoints. Each endpoint
requires an active Admin bearer token.

| Methods | Paths under `/api/v1` |
|---|---|
| POST, GET | `/warehouses` |
| GET | `/warehouses/{warehouse_id}`, `/warehouses/code/{code}` |
| PATCH | `/warehouses/{warehouse_id}` |
| POST, GET | `/warehouses/{warehouse_id}/zones` |
| GET, PATCH | `/storage-zones/{zone_id}` |
| POST, GET | `/storage-zones/{zone_id}/bins` |
| GET, PATCH | `/storage-bins/{bin_id}` |
| POST | Add `/activate` or `/deactivate` to the three UUID resource paths |

Example creation bodies for a warehouse, zone, and bin:

```json
{"code":"WH-NASHIK-001","name":"Nashik Warehouse","address_line_1":"Main Road","city":"Nashik","country":"IN"}
```

```json
{"code":"ZONE-A","name":"Refrigerated Zone","storage_type":"REFRIGERATED","min_temperature_c":"2.00","max_temperature_c":"8.00"}
```

```json
{"code":"BIN-001","name":"Bin 1","aisle":"A","rack":"01","shelf":"02"}
```

Listings support literal, case-insensitive search, active status, and
`page`, `page_size`, `sort_by`, and `sort_order`. Sort by `code`, `name`,
`created_at`, or `updated_at`. Page size defaults to 20 and is capped at 100.
Warehouses also filter by `city`, `state`, and `country`. Zones filter by
`storage_type`. Bins filter by `aisle`, `rack`, and `shelf`.

- `GET /api/v1/warehouses?search=nashik&country=IN&page=1&page_size=10`
- `GET /api/v1/warehouses/{warehouse_id}/zones?storage_type=REFRIGERATED&is_active=true`
- `GET /api/v1/storage-zones/{zone_id}/bins?aisle=A&sort_by=code&sort_order=desc`

## Supplier Management

The `suppliers` table holds company, address, tax, and payment-term data. Supplier
codes are normalized to uppercase and reserved permanently. The
`supplier_contacts` table holds multiple contacts per supplier, each with an email
or phone. The `supplier_products` table maps suppliers to products with one row
per pair. It stores the supplier SKU, purchase price and currency, lead time in
days, and minimum order quantity in the product's catalog unit. Only grams,
kilograms, milliliters, and liters support fractional quantities. Supplier
pricing is independent of the product's catalog cost. [Supplier ERD](docs/supplier-erd.md)

Assigning a primary contact or preferred supplier clears the previous
designation in the same transaction. Deactivation clears a designation on the
affected relationship. Active contacts require an active supplier. Active
mappings require an active supplier and product. Deactivate the relationships
before deactivating their parents and activate the parents before reactivating
relationships. Activate and deactivate requests are idempotent.

All routes use `/api/v1` and require an active Admin bearer token.

| Method | Path |
| --- | --- |
| POST, GET | `/suppliers` |
| GET | `/suppliers/code/{code}` |
| GET, PATCH | `/suppliers/{supplier_id}` |
| POST | `/suppliers/{supplier_id}/activate`, `/suppliers/{supplier_id}/deactivate` |
| POST, GET | `/suppliers/{supplier_id}/contacts` |
| GET, PATCH | `/supplier-contacts/{contact_id}` |
| POST | `/supplier-contacts/{contact_id}/activate`, `/supplier-contacts/{contact_id}/deactivate`, `/supplier-contacts/{contact_id}/set-primary` |
| POST, GET | `/suppliers/{supplier_id}/products` |
| GET | `/products/{product_id}/suppliers` |
| GET, PATCH | `/supplier-products/{mapping_id}` |
| POST | `/supplier-products/{mapping_id}/activate`, `/supplier-products/{mapping_id}/deactivate`, `/supplier-products/{mapping_id}/set-preferred` |

Example supplier, contact, and mapping request bodies follow in route order.
Replace the example product UUID with an existing product's ID.

```json
{"code":"fictional-01","name":"Fictional Supply Co","address_line_1":"1 Example Road","city":"Pune","postal_code":"001001","payment_terms_days":30}
```

```json
{"full_name":"Example Buyer","email":"buyer@example.com","is_primary":true}
```

```json
{"product_id":"e0ad863f-2687-4c66-b14f-3e0ac9371057","supplier_sku":"000-A/1","purchase_price":"12.50","currency":"INR","lead_time_days":5,"minimum_order_quantity":"2"}
```

Listings default to 20 results per page and accept up to 100. Search treats
search terms as literal case-insensitive substrings. Price ranges compare
stored amounts without currency conversion. Set `currency` to compare
listings in one currency.

- `GET /api/v1/suppliers?search=fictional&country=IN&is_active=true&page=1&page_size=10&sort_by=name`
- `GET /api/v1/suppliers/{supplier_id}/contacts?is_primary=true&is_active=true`
- `GET /api/v1/products/{product_id}/suppliers?currency=INR&max_purchase_price=25.00&max_lead_time_days=7&sort_by=purchase_price`

Run `python -m alembic upgrade head` against the configured database. Revision
`20261210_0005` adds the three supplier tables. Test downgrades only against the
dedicated disposable PostgreSQL database.

GSTIN checks validate structure only. The application does not check government
registration, qualification, or licenses. This release covers procurement
master data. Purchase orders, payments, receipts, and supplier performance
tracking are outside its scope. [Supplier requirements](docs/requirements/supplier-management.md)

## Batch and Expiry Management

`product_batches` stores product and optional supplier-lot traceability, date-only
manufacturing and expiry dates, and lifecycle status. Batch numbers are unique
per product after surrounding whitespace is trimmed and ASCII letters are
uppercased. Embedded characters and leading zeros are preserved. Products
configured for expiry tracking require an expiry date. An active supplier
mapping for the same product is required for new linked batches. Historical
links remain available after deactivation. [Batch expiry ERD](docs/batch-expiry-erd.md)

A batch starts ACTIVE and can enter QUARANTINED, RECALLED, or ARCHIVED. Admins
can explicitly release a quarantined batch while the product is active and the
batch is within its recorded expiry date, or move it to RECALLED or ARCHIVED.
Recall and archive are terminal. All transitions need a reason. Resolve active
batches before deactivating a product. The dedicated expiry correction action
requires a reason and a nonterminal batch. `batch_lifecycle_events` retains
creation, transitions, and corrections with the acting Admin and timestamp.
A correction records both the previous and corrected date.

Days remaining equal `expiry_date - as_of_date`. Set
`INVENTRA_BUSINESS_TIMEZONE` to an IANA timezone to choose the default business
date. It defaults to `Asia/Kolkata`. A product's policy overrides the global
`expiry_policies` row, which overrides application defaults of 90 near-expiry
days and 30 critical days. These are business thresholds. The prototype includes
the expiry date itself in the recorded validity period.

| Classification | Rule |
| --- | --- |
| NOT_APPLICABLE | No expiry date for a product that does not require one |
| EXPIRED | Fewer than zero days remaining |
| CRITICAL | From zero through the critical threshold |
| NEAR_EXPIRY | Above critical through the near-expiry threshold |
| VALID | Above the near-expiry threshold |

Reports classify current records using the reference date and current
policies. Summary counts include all lifecycle states and inactive products
by default. FEFO lists only active batches of active products whose expiry
date is on or after the reference date. Candidates sort by expiry,
manufacturing date with missing dates last, creation time, and UUID.
Candidate ordering conveys no stock availability or allocation. Pharmaceutical
safety certification, dispensing decisions, and regulatory validation are
outside scope. [Batch expiry requirements](docs/requirements/batch-expiry-management.md)

All routes use `/api/v1` and require an active Admin bearer token.

| Method | Path |
| --- | --- |
| POST, GET | `/products/{product_id}/batches` |
| GET | `/batches`, `/products/{product_id}/batches/number/{batch_number}` |
| GET, PATCH | `/batches/{batch_id}` |
| POST | `/batches/{batch_id}/quarantine`, `/batches/{batch_id}/release`, `/batches/{batch_id}/recall`, `/batches/{batch_id}/archive`, `/batches/{batch_id}/correct-expiry` |
| GET | `/batches/{batch_id}/events` |
| GET | `/expiry/summary`, `/expiry/expired`, `/expiry/critical`, `/expiry/near-expiry` |
| GET | `/products/{product_id}/batches/fefo` |
| GET, PUT | `/expiry/policy` |
| GET, PUT, DELETE | `/products/{product_id}/expiry-policy` |

Example batch, lifecycle action, expiry correction, and policy request bodies
follow in route order.

```json
{"batch_number":"000-A/1","supplier_batch_number":"000X","manufacturing_date":"2026-01-10","expiry_date":"2027-01-10"}
```

```json
{"reason":"Hold pending label review"}
```

```json
{"expiry_date":"2027-02-10","reason":"Corrected transcription from the lot label"}
```

```json
{"near_expiry_days":60,"critical_expiry_days":14}
```

Removing a product policy restores inherited behavior. Batch and audit history
remain available.

- `GET /api/v1/batches?search=000-A&lifecycle_status=ACTIVE&page=1&page_size=20&sort_by=expiry_date`
- `GET /api/v1/expiry/summary?as_of_date=2026-12-10&lifecycle_status=QUARANTINED`
- `GET /api/v1/products/{product_id}/batches/fefo?as_of_date=2026-12-10&limit=10`

Run `python -m alembic upgrade head` against the configured database.
Revision `20261210_0006` adds the batch, audit, and policy tables. Test
downgrades only on the dedicated disposable PostgreSQL database.

## Inventory and Stock Transactions

`inventory_balances` tracks physical quantities by product, optional batch, and
storage bin. Quantities use the catalog unit. Countable units require whole
quantities, and metric weight and volume units support three decimal places.
Products that require expiry tracking must use a batch. Zero-quantity balances
remain available for ledger reconciliation.

`stock_transactions` records each Admin posting, and `stock_movements` records
each balance change with its before and after quantity. Receipts and positive
adjustments create `stock_receipt_layers`. Transfers post equal OUT and IN
movements and preserve original receipt chronology. Every change in a post is
atomic. To correct a posting, create a compensating adjustment with a reason.
[Inventory ERD](docs/inventory-erd.md)

Normal issues can target a bin and batch or allocate automatically within a
warehouse. FEFO uses batch expiry ordering for expiry-tracked products. FIFO
uses original receipt times for other products, including receipts subsequently
transferred. Preview is read-only. Posting revalidates eligibility under locks.
Normal operations exclude expired or blocked batches and quarantine, damaged,
and returns zones. Controlled operations and lock ordering are documented in
the transaction workflow. [Posting workflow](docs/inventory-transaction-workflow.md)

Each posting needs a reason and an `Idempotency-Key` header. The scope is the
acting Admin and posting operation. New posts return HTTP 201. An equivalent
successful replay returns the original transaction with HTTP 200. Reusing the
key with a different payload returns HTTP 409. The server assigns timestamps
and Admin attribution.

`reorder_policies` stores manual product and warehouse thresholds. Low stock
means eligible quantity at or below the reorder point. Configured policies
include zero-stock products, even without balance rows. Summary rows group by
product, unit, and warehouse. Expiry exposure reports expired, critical,
near-expiry, and blocked quantities. Blocked quantity includes expired stock
and stock in restricted storage. Quarantine and recall affect eligibility
without removing physical stock. Physical balances provide no pharmaceutical
safety assurance. Stock reservations, valuation, automated procurement,
dispensing, and disposal are outside scope.

All routes below use `/api/v1` and require an active Admin bearer token.

| Method | Paths |
| --- | --- |
| GET | `/inventory/balances`, `/inventory/balances/{balance_id}`, `/inventory/products/{product_id}`, `/inventory/warehouses/{warehouse_id}`, `/inventory/batches/{batch_id}` |
| GET | `/inventory/summary`, `/inventory/low-stock`, `/inventory/expiry-exposure` |
| POST | `/inventory/allocation-preview` |
| POST | `/stock-transactions/in`, `/stock-transactions/out`, `/stock-transactions/transfer`, `/stock-transactions/adjustment` |
| GET | `/stock-transactions`, `/stock-transactions/{transaction_id}`, `/stock-transactions/{transaction_id}/movements`, `/stock-movements` |
| POST, GET | `/reorder-policies` |
| GET, PATCH | `/reorder-policies/{policy_id}` |
| POST | `/reorder-policies/{policy_id}/activate`, `/reorder-policies/{policy_id}/deactivate` |

Example receipt body for `POST /api/v1/stock-transactions/in` with
`Idempotency-Key: demo-receipt-01`. Replace the example UUIDs with existing IDs.

```json
{"product_id":"00000000-0000-0000-0000-000000000001","batch_id":"00000000-0000-0000-0000-000000000002","storage_bin_id":"00000000-0000-0000-0000-000000000003","quantity":"100","reason":"Recorded receipt of fictional stock"}
```

Example automatic issue body for `POST /api/v1/stock-transactions/out`.
Use `product_id`, `warehouse_id`, and `quantity` for allocation preview.

```json
{"product_id":"00000000-0000-0000-0000-000000000001","warehouse_id":"00000000-0000-0000-0000-000000000004","quantity":"25","reason":"Recorded stock issue"}
```

Listings default to 20 results per page and accept up to 100.

- `GET /api/v1/inventory/balances?search=lot&page=1&page_size=20&sort_by=quantity_on_hand`
- `GET /api/v1/inventory/expiry-exposure?positive_only=true`
- `GET /api/v1/stock-movements?movement_direction=OUT&page_size=20`

Run `python -m alembic upgrade head` to apply revision `20261210_0007`. Test
downgrades only against the dedicated disposable PostgreSQL database.
[Inventory requirements](docs/requirements/inventory-stock-management.md)

## Purchase and Sales Management

Customer codes are normalized and immutable. Customer records store business
contact details, and GSTIN checks are structural. Create a draft purchase order
with a supplier and warehouse, or a draft sales order with a customer and
warehouse. Add, edit, or remove draft items. Confirmation validates active
resources, compatible currency, and minimum supplier quantities where applicable.
Default prices and units are captured at confirmation. Explicit unit-price
overrides remain in effect. Line totals round half up to two decimal places,
and order totals sum rounded line totals.

Confirmation leaves physical stock unchanged. Post a goods receipt to increase
stock, or a sales dispatch to decrease eligible stock using FEFO or receipt-based
FIFO. A receipt can split one purchase item across batches and bins in the order
warehouse. For a new batch include its number, and include manufacturing and
expiry dates when known and required. Dispatch lines link to the stock ledger
for actual batch and bin traceability. Any failure rolls back the entire
document, stock effects, and order event. [Order ERD](docs/purchase-sales-erd.md)

Cancel only before any receipt or dispatch. Close a partially completed order
with a reason to cancel its remainder. Received, fulfilled, closed, and cancelled
orders are terminal. Posted history and events are append-only. Receipt and
dispatch POSTs require an `Idempotency-Key` scoped to the acting Admin and
operation. New posts return 201, equivalent replays return the original
document with 200, and conflicting keys return 409.
[Procurement workflow](docs/procurement-workflow.md) · [Sales fulfillment workflow](docs/sales-fulfillment-workflow.md)

All routes use `/api/v1` and require an active Admin.

| Methods | Paths |
| --- | --- |
| POST, GET | `/customers`, `/purchase-orders`, `/sales-orders` |
| GET, PATCH | `/customers/{customer_id}`, `/purchase-orders/{order_id}`, `/sales-orders/{order_id}` |
| GET | `/customers/code/{code}` |
| POST | `/customers/{customer_id}/activate`, `/customers/{customer_id}/deactivate` |
| POST | `/purchase-orders/{order_id}/items`, `/sales-orders/{order_id}/items` |
| PATCH, DELETE | `/purchase-orders/{order_id}/items/{item_id}`, `/sales-orders/{order_id}/items/{item_id}` |
| POST | `/purchase-orders/{order_id}/confirm`, `/purchase-orders/{order_id}/cancel`, `/purchase-orders/{order_id}/close` |
| POST | `/sales-orders/{order_id}/confirm`, `/sales-orders/{order_id}/cancel`, `/sales-orders/{order_id}/close` |
| GET | `/purchase-orders/{order_id}/events`, `/sales-orders/{order_id}/events` |
| POST, GET | `/purchase-orders/{order_id}/receipts`, `/sales-orders/{order_id}/dispatches` |
| GET | `/goods-receipts`, `/goods-receipts/{receipt_id}`, `/sales-dispatches`, `/sales-dispatches/{dispatch_id}` |
| GET | `/reports/procurement/summary`, `/reports/procurement/supplier-performance`, `/reports/procurement/open-orders` |
| GET | `/reports/sales/summary`, `/reports/sales/product-performance`, `/reports/sales/daily-demand`, `/reports/sales/open-orders` |

Example receipt and dispatch bodies. Replace the sample UUIDs with existing IDs
and send a new `Idempotency-Key` header for each intended post.

```json
{"items":[{"purchase_order_item_id":"00000000-0000-0000-0000-000000000001","storage_bin_id":"00000000-0000-0000-0000-000000000002","received_quantity":"60","new_batch":{"batch_number":"LOT-01","expiry_date":"2028-01-10"}}]}
```

```json
{"items":[{"sales_order_item_id":"00000000-0000-0000-0000-000000000003","dispatched_quantity":"20"}]}
```

Summaries and open-order reports filter by recorded order date. Summaries
include the matching statuses, including drafts and cancelled orders unless
filtered. Ordered quantity is the line quantity, and posted quantity is actual
receipt or dispatch quantity. Outstanding quantity counts only open confirmed
or partially completed lines. Product completion rates divide posted quantity
by ordered quantity within each product, unit, and currency group. Currency
totals sum rounded line values. Gross fulfilled sales value uses cumulative
dispatched quantities and confirmed prices.

Supplier performance filters by receipt business date. Each posted receipt
counts once, including partial deliveries. Lead time is days from confirmation
to receipt. The on-time denominator includes only receipts with an expected date.
Daily sales demand groups originally ordered quantities on the confirmation
business date and excludes cancelled orders. Use the posted quantity and value
in sales summaries to see actual fulfillment.

- `GET /api/v1/reports/procurement/open-orders?currency=INR&page=1&page_size=20`
- `GET /api/v1/reports/sales/daily-demand?date_from=2026-01-01&date_to=2026-12-31`

Run `python -m alembic upgrade head` to apply revision `20261210_0008`. Use the
dedicated disposable database for downgrade tests. These workflows exclude
payments, taxes, invoices, reservations, backorders, returns, financial
accounting, automatic procurement, and pharmaceutical dispensing.
[Purchase and sales requirements](docs/requirements/purchase-sales-management.md)

## Data Engineering

Apply Alembic revision `20261210_0009` to the analytics database with
`python -m alembic upgrade head`, using that database as the application's
migration target. The migration creates the `analytics` schema. Set
`INVENTRA_ANALYTICS_DATABASE_URL` for pipeline writes. For operational jobs,
set `INVENTRA_SOURCE_DATABASE_URL` to an operational database with read access
to the projected source tables. The API reads monitoring metadata from the
database configured for the application.

```powershell
python -m inventra_ai.data_engineering.cli synthetic --profile fixture
python -m inventra_ai.data_engineering.cli full --source synthetic --profile fixture
python -m inventra_ai.data_engineering.cli full --source operational
python -m inventra_ai.data_engineering.cli incremental --source operational
python -m inventra_ai.data_engineering.cli status
python -m inventra_ai.data_engineering.cli datasets
python -m inventra_ai.data_engineering.cli quality --source synthetic --bundle <bundle-id>
```

Place `--config configs/data_engineering/example.toml` before the subcommand
to override defaults. The `synthetic` command writes fictional source JSON.
The `full` and `incremental` commands publish analytics and feature datasets.
`build-datasets` runs a full pipeline, including rebuilding the feature
datasets. The quality command verifies the manifests and checksums of a
published bundle under `data/features/<source>/<bundle-id>`.

The feature bundles cover demand forecasting, expiry risk, supplier
performance, and movement anomalies. Their manifests identify inputs,
targets, split boundaries, source provenance, and checksums. Feature history
uses observations available by prediction time. Missing outcomes are
censored where applicable, and the chronological splits purge observations
whose targets would cross a split boundary.

Admin-only monitoring is under `/api/v1/data-engineering`. Use `/summary`,
`/pipelines`, `/runs`, `/runs/{run_id}`, `/runs/{run_id}/quality`,
`/datasets`, and `/datasets/{dataset_id}` to inspect the pipeline.

After a failed run, inspect its recorded quality results and failure reason,
correct the source or configuration, and retry. A failed load rolls back its
analytical database writes and watermark updates. Use a full operational run to
reconcile changes outside the incremental overlap. Use the registered dataset
versions to identify published bundles, and verify a bundle before consuming
it.

[Data engineering requirements](docs/requirements/data-engineering.md) ·
[Architecture](docs/data-engineering-architecture.md) ·
[Analytics ERD](docs/analytics-erd.md) ·
[Source dictionary](docs/data-dictionary.md) ·
[Lineage](docs/data-lineage.md) ·
[Dataset catalog](docs/dataset-catalog.md) ·
[Feature definitions](docs/feature-engineering.md) ·
[Leakage prevention](docs/data-leakage-prevention.md) ·
[Runbook](docs/data-pipeline-runbook.md)

## Data Analytics and Business Intelligence

The active-Admin API under `/api/v1/analytics` reads the DEV-018 analytics
publication. Set `source_type=OPERATIONAL` or `source_type=SYNTHETIC` for
every request. The dashboard includes business KPIs, trends, stock and expiry
exposure, supplier performance, segmentation, and publication freshness.
Dedicated endpoints provide filters, paginated rows, Plotly specifications,
verified dataset exploration, and CSV or Excel exports.

```powershell
python -m inventra_ai.analytics.cli dashboard --source SYNTHETIC --from 2025-01-01 --to 2025-03-06
```

Use `INVENTRA_ANALYTICS_CONFIG` for a server-controlled configuration file.
The example in `configs/analytics/example.toml` shows reporting bounds,
classification thresholds, and the artifact root shared with DEV-018.

[Requirements](docs/requirements/data-analytics.md) ·
[Architecture](docs/analytics-architecture.md) ·
[Metric catalog](docs/analytics-metric-catalog.md) ·
[API guide](docs/analytics-api-guide.md) ·
[ABC-XYZ method](docs/abc-xyz-analysis.md) ·
[Reporting guide](docs/analytics-reporting-guide.md)

## Machine Learning and Predictive Intelligence

Train from DEV-018 versioned datasets with `python -m inventra_ai.ml.cli`.
The Admin-only API at `/api/v1/ml` serves advisory demand forecasts, expiry-risk
scores, supplier delay estimates and inventory anomaly scores. An Admin must
explicitly activate a validated version for its source.

[Requirements](docs/requirements/machine-learning.md) ·
[Architecture](docs/ml-architecture.md) ·
[Training](docs/ml-training-guide.md) · [Models](docs/ml-model-catalog.md) ·
[Evaluation](docs/ml-evaluation-guide.md) · [Registry](docs/ml-model-registry.md) ·
[Prediction API](docs/ml-prediction-api-guide.md) · [Monitoring](docs/ml-monitoring-guide.md)

## Deep Learning and Neural Network Intelligence

Train CPU-first PyTorch models with `python -m inventra_ai.deep_learning.cli`.
Neural models reuse the ML registry, activation, prediction and monitoring routes.
The Admin-only `/api/v1/deep-learning` endpoints expose architecture, model,
training and comparison metadata.

[Requirements](docs/requirements/deep-learning.md) ·
[Architecture](docs/deep-learning-architecture.md) ·
[Model catalog](docs/neural-network-model-catalog.md) ·
[Training](docs/deep-learning-training-guide.md) ·
[Sequences](docs/time-series-sequence-guide.md) ·
[Comparison](docs/ml-vs-dl-comparison.md) ·
[TensorBoard](docs/tensorboard-guide.md) ·
[API](docs/deep-learning-api-guide.md)

## Generative AI and RAG

Install `.[genai]` for knowledge ingestion and retrieval. PostgreSQL requires
the pgvector extension for the GenAI migration. Configure an explicit provider
through `INVENTRA_GENAI_CONFIG`. The assistant uses active Admin authorization,
private knowledge bases, and read-only inventory and analytical evidence.

[Requirements](docs/requirements/genai-rag.md) ·
[Architecture](docs/genai-architecture.md) ·
[RAG](docs/rag-architecture.md) ·
[Knowledge bases](docs/knowledge-base-guide.md) ·
[Ingestion](docs/document-ingestion-guide.md) ·
[Vector retrieval](docs/embedding-vectorstore-guide.md) ·
[Prompts](docs/prompt-engineering-guide.md) ·
[API](docs/ai-assistant-api-guide.md) ·
[Evaluation](docs/rag-evaluation-guide.md) ·
[Security](docs/genai-security-guide.md) ·
[Monitoring](docs/genai-monitoring-guide.md)

## Lint and Test

```powershell
python -m ruff check .
python -m pytest -v
python -m pip check
```

For real PostgreSQL tests, use the dedicated disposable `inventra_ai_test`
database. Set the test URL in PowerShell using the same URL format and the
test role's own credentials. Keep this URL out of committed files.

```powershell
$env:INVENTRA_TEST_DATABASE_URL = Read-Host 'Dedicated PostgreSQL test URL'
$env:INVENTRA_REQUIRE_POSTGRESQL = '1'
python -m pytest -v -m postgresql
```

The integration suite checks connectivity, readiness, Admin login and
authorization, concurrent initialization, and the Alembic upgrade,
downgrade, and re-upgrade on the disposable database. CI requires all
integration tests against its disposable PostgreSQL 16 service. Locally, the integration tests
are skipped if the test URL is absent and the requirement flag is unset.
Starlette currently emits a deprecation warning for the HTTPX-backed
TestClient. HTTPX is retained for compatibility with the supported versions.

## Development Status

Under active development. The FastAPI backend foundation is in place.

## License

MIT License.

## Agentic AI

Install the optional agent dependencies with `python -m pip install -e ".[genai,agents]"`.
Apply migrations to a PostgreSQL database with pgvector, then use the Admin
API or local CLI for bounded advisory workflows.

Set `INVENTRA_AGENTS_CONFIG` to `configs/agentic_ai/demo.toml` and run
`python -m inventra_ai.agentic_ai.cli evaluate` for fictional deterministic
routing and quantity examples.

- [Architecture](docs/agentic-ai-architecture.md)
- [API and CLI](docs/agentic-ai-api-guide.md)
- [Human approval](docs/human-approval-workflow.md)
- [Security](docs/agent-security-guide.md)

## Automation workflows

See the [automation architecture](docs/automation-architecture.md),
[n8n setup](docs/n8n-setup-guide.md), [workflow catalog](docs/n8n-workflow-catalog.md),
and [runbook](docs/automation-runbook.md). The ten n8n exports are inactive
by default. Backend enablement and n8n activation are separate controls.


## Frontend workspace

The React workspace is in `frontend/`. Use Node.js 24 LTS, run `npm ci`
and `npm run dev` there, and open `http://127.0.0.1:5173`. The local Vite
proxy expects FastAPI at `http://127.0.0.1:8000`.

See the [setup guide](docs/frontend-setup-guide.md),
[route catalog](docs/frontend-route-catalog.md),
[architecture](docs/frontend-architecture.md), and
[testing guide](docs/frontend-testing-guide.md).
