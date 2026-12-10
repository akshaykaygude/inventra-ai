# Supplier management data model

```mermaid
erDiagram
    SUPPLIERS ||--o{ SUPPLIER_CONTACTS : has
    SUPPLIERS ||--o{ SUPPLIER_PRODUCTS : offers
    PRODUCTS ||--o{ SUPPLIER_PRODUCTS : sourced_through

    SUPPLIERS {
        uuid id PK
        string code UK
        string name
        string business_name
        string email
        string phone
        string website
        string gstin
        string tax_id
        string address_line_1
        string city
        string country
        int payment_terms_days
        boolean is_active
    }
    SUPPLIER_CONTACTS {
        uuid id PK
        uuid supplier_id FK
        string full_name
        string designation
        string email
        string phone
        boolean is_primary
        boolean is_active
    }
    PRODUCTS {
        uuid id PK
        string sku UK
        string unit_of_measure
        boolean is_active
    }
    SUPPLIER_PRODUCTS {
        uuid id PK
        uuid supplier_id FK
        uuid product_id FK
        string supplier_sku
        decimal purchase_price
        string currency
        int lead_time_days
        decimal minimum_order_quantity
        boolean is_preferred
        boolean is_active
    }
```

The supplier-product pair is unique across all lifecycle states. Partial unique
indexes enforce one active primary contact per supplier and one active
preferred mapping per product. All three foreign keys use `ON DELETE RESTRICT`.
The supplier tables track creation and update timestamps with time zones.
