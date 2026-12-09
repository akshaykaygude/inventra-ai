# Product catalog relationships

```mermaid
erDiagram
    CATEGORY ||--o{ PRODUCT : groups
    CATEGORY {
        uuid id PK
        varchar name UK "case-insensitive index"
        text description
        boolean is_active
        timestamptz created_at
        timestamptz updated_at
    }
    PRODUCT {
        uuid id PK
        uuid category_id FK
        varchar name
        varchar sku UK
        varchar barcode UK "nullable"
        text description
        varchar brand
        varchar unit_of_measure
        numeric cost_price "14 digits, 2 decimal places"
        numeric selling_price "14 digits, 2 decimal places"
        varchar currency
        boolean requires_expiry_tracking
        boolean is_active
        timestamptz created_at
        timestamptz updated_at
    }
```

Every product has exactly one category. PostgreSQL restricts deletion of
referenced categories. The API exposes activation and deactivation.
