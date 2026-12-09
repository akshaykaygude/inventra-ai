# Warehouse storage hierarchy

```mermaid
erDiagram
    WAREHOUSE ||--o{ STORAGE_ZONE : contains
    STORAGE_ZONE ||--o{ STORAGE_BIN : contains
    WAREHOUSE {
        uuid id PK
        varchar code UK
        varchar name
        varchar country
        varchar postal_code
        numeric latitude
        numeric longitude
        boolean is_active
    }
    STORAGE_ZONE {
        uuid id PK
        uuid warehouse_id FK
        varchar code "unique within warehouse"
        varchar name
        varchar storage_type
        numeric min_temperature_c
        numeric max_temperature_c
        boolean is_active
    }
    STORAGE_BIN {
        uuid id PK
        uuid zone_id FK
        varchar code "unique within zone"
        varchar name
        varchar aisle
        varchar rack
        varchar shelf
        boolean is_active
    }
```

Both foreign keys restrict parent deletion. Bin responses derive the location
identifier from the three stored codes.
