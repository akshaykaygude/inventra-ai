# Sales fulfillment workflow

```mermaid
stateDiagram-v2
    [*] --> DRAFT
    DRAFT --> CONFIRMED: Validate customer, products and warehouse
    DRAFT --> CANCELLED: Cancel with reason
    CONFIRMED --> CANCELLED: Cancel before dispatch
    CONFIRMED --> PARTIALLY_FULFILLED: Post part of order
    CONFIRMED --> FULFILLED: Post entire order
    PARTIALLY_FULFILLED --> PARTIALLY_FULFILLED: Post another dispatch
    PARTIALLY_FULFILLED --> FULFILLED: Dispatch remaining items
    PARTIALLY_FULFILLED --> CLOSED: Close remainder with reason
```

Prices and units are captured at confirmation. Default prices use the catalog
at confirmation, and explicit overrides remain in effect. Confirmation
records customer demand without reserving stock. Dispatch allocates eligible
stock within the order warehouse using existing FEFO or receipt-based FIFO and
traces each actual batch and bin through stock movements.

Order writes take the order header and affected item locks first. Confirmation
and posting then lock products in UUID order, followed by the supplier or
customer, warehouse and inventory locks. Lifecycle guards check open orders
under the related resource locks without taking order locks. Posted documents
claim Admin and operation scoped keys. Internal inventory keys use a namespace
unavailable to direct stock API callers. Deadlocks and serialization failures
can be retried after rollback. A failure on any dispatch line leaves all
order quantities, stock balances, layers and ledger history unchanged.
