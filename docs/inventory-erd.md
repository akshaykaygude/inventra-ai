# Inventory data model

```mermaid
erDiagram
    PRODUCTS ||--o{ INVENTORY_BALANCES : holds
    PRODUCT_BATCHES o|--o{ INVENTORY_BALANCES : identifies
    STORAGE_BINS ||--o{ INVENTORY_BALANCES : stores
    ADMINS ||--o{ STOCK_TRANSACTIONS : posts
    STOCK_TRANSACTIONS ||--|{ STOCK_MOVEMENTS : contains
    INVENTORY_BALANCES ||--o{ STOCK_MOVEMENTS : records
    INVENTORY_BALANCES ||--o{ STOCK_RECEIPT_LAYERS : retains
    STOCK_MOVEMENTS ||--o{ STOCK_RECEIPT_LAYERS : originates
    PRODUCTS ||--o{ REORDER_POLICIES : configures
    WAREHOUSES ||--o{ REORDER_POLICIES : scopes
    INVENTORY_BALANCES {
        uuid id PK
        uuid product_id FK
        uuid batch_id FK
        uuid storage_bin_id FK
        decimal quantity_on_hand
    }
    STOCK_TRANSACTIONS {
        uuid id PK
        uuid performed_by_admin_id FK
        string transaction_number UK
        string transaction_type
        string idempotency_key
        string request_fingerprint
    }
    STOCK_MOVEMENTS {
        uuid id PK
        uuid transaction_id FK
        uuid inventory_balance_id FK
        uuid product_id FK
        uuid batch_id FK
        uuid storage_bin_id FK
        int position
        string movement_direction
        decimal quantity
        decimal quantity_before
        decimal quantity_after
    }
    STOCK_RECEIPT_LAYERS {
        uuid balance_id PK,FK
        uuid origin_movement_id PK,FK
        decimal quantity_remaining
    }
    REORDER_POLICIES {
        uuid id PK
        uuid product_id FK
        uuid warehouse_id FK
        decimal minimum_stock
        decimal reorder_point
        decimal maximum_stock
        boolean is_active
    }
```

Balance scope uniqueness treats null batch IDs as equal. The optional batch and
product share a composite foreign key. The movement foreign key matches the
balance's product and bin, and a database trigger compares the nullable batch.
Transactions and movements reject updates and deletion. A receipt layer carries
the remaining quantity from an original receipt or positive adjustment at one
balance. Transfers preserve the originating movement ID when splitting or
combining layer quantities.
