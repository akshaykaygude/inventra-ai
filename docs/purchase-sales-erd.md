# Purchase and sales data model

```mermaid
erDiagram
    SUPPLIERS ||--o{ PURCHASE_ORDERS : receives
    CUSTOMERS ||--o{ SALES_ORDERS : places
    WAREHOUSES ||--o{ PURCHASE_ORDERS : receives_into
    WAREHOUSES ||--o{ SALES_ORDERS : dispatches_from
    ADMINS ||--o{ PURCHASE_ORDERS : creates
    ADMINS ||--o{ SALES_ORDERS : creates
    PURCHASE_ORDERS ||--o{ PURCHASE_ORDER_ITEMS : contains
    SALES_ORDERS ||--o{ SALES_ORDER_ITEMS : contains
    PRODUCTS ||--o{ PURCHASE_ORDER_ITEMS : identifies
    PRODUCTS ||--o{ SALES_ORDER_ITEMS : identifies
    SUPPLIER_PRODUCTS ||--o{ PURCHASE_ORDER_ITEMS : supplies
    PURCHASE_ORDERS ||--|{ PURCHASE_ORDER_EVENTS : records
    SALES_ORDERS ||--|{ SALES_ORDER_EVENTS : records
    PURCHASE_ORDERS ||--o{ GOODS_RECEIPTS : receives
    GOODS_RECEIPTS ||--|{ GOODS_RECEIPT_ITEMS : contains
    PURCHASE_ORDER_ITEMS ||--o{ GOODS_RECEIPT_ITEMS : allocates_to
    PRODUCT_BATCHES o|--o{ GOODS_RECEIPT_ITEMS : identifies
    STORAGE_BINS ||--o{ GOODS_RECEIPT_ITEMS : stores
    SALES_ORDERS ||--o{ SALES_DISPATCHES : fulfills
    SALES_DISPATCHES ||--|{ SALES_DISPATCH_ITEMS : contains
    SALES_ORDER_ITEMS ||--o{ SALES_DISPATCH_ITEMS : fulfills
    STOCK_TRANSACTIONS ||--o| GOODS_RECEIPT_ITEMS : posts
    STOCK_TRANSACTIONS ||--o| SALES_DISPATCH_ITEMS : posts
    STOCK_TRANSACTIONS ||--|{ STOCK_MOVEMENTS : traces
```

Composite foreign keys tie purchase items to the same supplier and product as
their mapping, tie both posting item types to their owning order, and ensure
a receipt batch belongs to its product. Order events and posted headers and
items reject updates and deletes. Sales dispatches trace actual batches and
bins through each line's stock transaction and movements.
