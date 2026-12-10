# Batch and expiry data model

```mermaid
erDiagram
    PRODUCTS ||--o{ PRODUCT_BATCHES : identifies
    SUPPLIER_PRODUCTS o|--o{ PRODUCT_BATCHES : traces
    PRODUCT_BATCHES ||--|{ BATCH_LIFECYCLE_EVENTS : records
    ADMINS ||--o{ BATCH_LIFECYCLE_EVENTS : performs
    PRODUCTS o|--o| EXPIRY_POLICIES : overrides

    PRODUCTS {
        uuid id PK
        string sku UK
        boolean requires_expiry_tracking
        boolean is_active
    }
    SUPPLIER_PRODUCTS {
        uuid id PK
        uuid product_id FK
        uuid supplier_id FK
    }
    PRODUCT_BATCHES {
        uuid id PK
        uuid product_id FK
        uuid supplier_product_id FK
        string batch_number
        string supplier_batch_number
        date manufacturing_date
        date expiry_date
        text notes
        string lifecycle_status
        datetime created_at
        datetime updated_at
    }
    BATCH_LIFECYCLE_EVENTS {
        uuid id PK
        uuid batch_id FK
        uuid changed_by_admin_id FK
        string event_type
        string previous_status
        string new_status
        text reason
        date previous_expiry_date
        date corrected_expiry_date
        datetime created_at
    }
    ADMINS {
        uuid id PK
    }
    EXPIRY_POLICIES {
        uuid id PK
        uuid product_id FK
        int near_expiry_days
        int critical_expiry_days
        datetime created_at
        datetime updated_at
    }
```

A batch is unique by product and normalized batch number. A composite foreign
key constrains the optional supplier mapping to the same product. All
foreign keys use restrictive deletion. Lifecycle and expiry correction events
are append-only. One policy row can have a null product ID for global defaults,
and each product can have at most one override.
