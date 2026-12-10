"""Post idempotent stock commands, ledger entries and receipt layer changes."""

import json
from collections import defaultdict
from datetime import date
from decimal import Decimal
from hashlib import sha256
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from inventra_ai.models import (
    InventoryBalance,
    Product,
    ProductBatch,
    StockMovement,
    StockTransaction,
)
from inventra_ai.models.product_batch import BatchStatus
from inventra_ai.models.stock_movement import MovementDirection
from inventra_ai.models.stock_transaction import StockType
from inventra_ai.repositories import inventory_balance as balances
from inventra_ai.repositories import stock_movement as movements
from inventra_ai.repositories import stock_transaction as transactions
from inventra_ai.schemas.inventory import MAX_QUANTITY
from inventra_ai.schemas.stock_transaction import (
    StockAdjustmentRequest,
    StockInRequest,
    StockOutRequest,
    StockRequest,
    StockTransactionResponse,
    StockTransferRequest,
)
from inventra_ai.services.catalog import (
    CatalogConflict,
    CatalogNotFound,
    CatalogValidationError,
    catalog_write,
)
from inventra_ai.services.inventory_allocation import plan, validate_unit
from inventra_ai.services.product import get_product
from inventra_ai.services.product_batch import get_batch
from inventra_ai.services.storage_bin import get_bin
from inventra_ai.services.storage_zone import get_zone
from inventra_ai.services.warehouse import get_warehouse


def request_fingerprint(data: BaseModel) -> str:
    payload = json.dumps(
        data.model_dump(mode="json"), sort_keys=True, separators=(",", ":")
    )
    return sha256(payload.encode("utf-8")).hexdigest()


def require_transaction(session: Session, transaction_id: UUID) -> StockTransaction:
    record = transactions.get(session, transaction_id)
    if record is None:
        raise CatalogNotFound("Stock transaction not found")
    return record


def _lock_locations(session: Session, *bin_ids: UUID) -> dict[UUID, str]:
    ids = set(bin_ids)
    lineage = balances.lineage(session, ids)
    if len(lineage) != len(ids):
        raise CatalogNotFound("Storage bin not found")
    warehouses = {
        key: get_warehouse(session, key, lock=True)
        for key in sorted({warehouse_id for _, _, warehouse_id in lineage})
    }
    zones = {
        key: get_zone(session, key, lock=True)
        for key in sorted({zone_id for _, zone_id, _ in lineage})
    }
    bins = {key: get_bin(session, key, lock=True) for key in sorted(ids)}
    for bin_id, zone_id, warehouse_id in lineage:
        if not (
            bins[bin_id].is_active
            and zones[zone_id].is_active
            and warehouses[warehouse_id].is_active
        ):
            raise CatalogConflict("Stock posting requires active storage locations")
    return {bin_id: zones[zone_id].storage_type for bin_id, zone_id, _ in lineage}


def _batch(
    session: Session, product: Product, batch_id: UUID | None
) -> ProductBatch | None:
    if batch_id is None:
        if product.requires_expiry_tracking:
            raise CatalogValidationError("This product requires a batch")
        return None
    batch = get_batch(session, batch_id)
    if batch.product_id != product.id:
        raise CatalogValidationError("The batch belongs to another product")
    if product.requires_expiry_tracking and batch.expiry_date is None:
        raise CatalogValidationError("The batch requires an expiry date")
    return batch


def _blocked(batch: ProductBatch | None, as_of: date) -> bool:
    return batch is not None and (
        batch.lifecycle_status != BatchStatus.ACTIVE
        or (batch.expiry_date is not None and batch.expiry_date < as_of)
    )


def _normal(zone_type: str, blocked: bool) -> None:
    if blocked or zone_type in balances.RESTRICTED_ZONES:
        raise CatalogConflict(
            "The batch or location is blocked for normal stock operations"
        )


class Posting:
    """Accumulate ordered movements for a single already-claimed transaction."""

    def __init__(self, session: Session, transaction_id: UUID):
        self.session = session
        self.transaction_id = transaction_id
        self.position = 0

    def movement(
        self, balance: InventoryBalance, direction: MovementDirection, amount: Decimal
    ) -> StockMovement:
        before = balance.quantity_on_hand
        after = (
            before + amount if direction == MovementDirection.IN else before - amount
        )
        if after < 0:
            raise CatalogConflict("Insufficient stock")
        if after > MAX_QUANTITY:
            raise CatalogConflict("The resulting balance exceeds supported quantity")
        self.position += 1
        balance.quantity_on_hand = after
        movement = StockMovement(
            transaction_id=self.transaction_id,
            position=self.position,
            inventory_balance_id=balance.id,
            product_id=balance.product_id,
            batch_id=balance.batch_id,
            storage_bin_id=balance.storage_bin_id,
            movement_direction=direction,
            quantity=amount,
            quantity_before=before,
            quantity_after=after,
        )
        movements.append(self.session, movement)
        self.session.flush()
        return movement

    def debit(self, balance: InventoryBalance | None, amount: Decimal):
        if balance is None or balance.quantity_on_hand < amount:
            raise CatalogConflict("Insufficient stock")
        remaining = amount
        origins = []
        for layer in balances.receipt_layers(self.session, balance.id):
            used = min(layer.quantity_remaining, remaining)
            layer.quantity_remaining -= used
            origins.append((layer.origin_movement_id, used))
            remaining -= used
            if remaining == 0:
                break
        if remaining:
            raise CatalogConflict("Stock receipt provenance does not reconcile")
        self.movement(balance, MovementDirection.OUT, amount)
        return origins

    def credit(
        self,
        balance: InventoryBalance,
        amount: Decimal,
        origins: list[tuple[UUID, Decimal]] | None = None,
    ) -> None:
        movement = self.movement(balance, MovementDirection.IN, amount)
        for origin_id, quantity in (
            origins if origins is not None else [(movement.id, amount)]
        ):
            balances.add_layer(self.session, balance.id, origin_id, quantity)


def _automatic_out(
    posting: Posting,
    product: Product,
    data: StockOutRequest,
    as_of: date,
) -> None:
    warehouse = get_warehouse(posting.session, data.warehouse_id, lock=True)
    if not warehouse.is_active:
        raise CatalogConflict("Allocation requires an active warehouse")
    allocations = plan(posting.session, product, warehouse.id, data.quantity, as_of)
    totals = defaultdict(Decimal)
    for line in allocations:
        totals[line.inventory_balance_id] += line.quantity
    if sum(totals.values(), Decimal("0")) != data.quantity:
        raise CatalogConflict("Insufficient eligible stock")
    locked = {
        key: balances.get(posting.session, key, lock=True) for key in sorted(totals)
    }
    for key, quantity in totals.items():
        posting.debit(locked[key], quantity)


def _transfer(
    posting: Posting,
    data: StockTransferRequest,
    blocked: bool,
) -> None:
    zones = _lock_locations(
        posting.session, data.source_bin_id, data.destination_bin_id
    )
    source_type, destination_type = (
        zones[data.source_bin_id],
        zones[data.destination_bin_id],
    )
    if data.controlled_relocation:
        if destination_type not in balances.RESTRICTED_ZONES:
            raise CatalogConflict(
                "Controlled relocation requires restricted destination storage"
            )
    else:
        _normal(source_type, blocked)
        _normal(destination_type, blocked)
    locked = {
        bin_id: balances.by_scope(
            posting.session,
            data.product_id,
            data.batch_id,
            bin_id,
            create=bin_id == data.destination_bin_id,
        )
        for bin_id in sorted(zones)
    }
    origins = posting.debit(locked[data.source_bin_id], data.quantity)
    posting.credit(locked[data.destination_bin_id], data.quantity, origins)


def _single_bin(
    posting: Posting,
    data: StockInRequest | StockOutRequest | StockAdjustmentRequest,
    kind: StockType,
    batch: ProductBatch | None,
    blocked: bool,
) -> None:
    zone = _lock_locations(posting.session, data.storage_bin_id)[data.storage_bin_id]
    if isinstance(data, StockInRequest) and data.controlled_quarantine:
        if (
            zone != "QUARANTINE"
            or batch is None
            or batch.lifecycle_status != BatchStatus.QUARANTINED
        ):
            raise CatalogConflict(
                "Controlled receipt requires a quarantined batch and quarantine zone"
            )
    elif kind != StockType.ADJUSTMENT_OUT:
        _normal(zone, blocked)
    inbound = kind in {StockType.STOCK_IN, StockType.ADJUSTMENT_IN}
    balance = balances.by_scope(
        posting.session,
        data.product_id,
        data.batch_id,
        data.storage_bin_id,
        create=inbound,
    )
    if inbound:
        posting.credit(balance, data.quantity)
    else:
        posting.debit(balance, data.quantity)


def _apply(
    session: Session, transaction: StockTransaction, data: StockRequest, as_of: date
) -> None:
    product = get_product(session, data.product_id, lock=True)
    if not product.is_active:
        raise CatalogConflict("Stock posting requires an active product")
    validate_unit(product, data.quantity)
    posting = Posting(session, transaction.id)
    if isinstance(data, StockOutRequest) and data.warehouse_id is not None:
        _automatic_out(posting, product, data, as_of)
        return
    batch = _batch(session, product, data.batch_id)
    blocked = _blocked(batch, as_of)
    if isinstance(data, StockTransferRequest):
        _transfer(posting, data, blocked)
    else:
        _single_bin(posting, data, transaction.transaction_type, batch, blocked)


def post_in_transaction(
    session: Session,
    admin_id: UUID,
    kind: StockType,
    key: str,
    data: StockRequest,
    as_of: date,
) -> tuple[StockTransaction, bool]:
    """Post under the caller's transaction, without committing or retrying."""
    if not session.in_transaction():
        raise RuntimeError("Stock posting requires a transaction")
    fingerprint = request_fingerprint(data)
    transaction, created = transactions.claim(
        session,
        admin_id,
        kind,
        key,
        fingerprint,
        data,
    )
    if not created and transaction.request_fingerprint != fingerprint:
        raise CatalogConflict("Idempotency key already used with a different request")
    if created:
        _apply(session, transaction, data, as_of)
    return transaction, created


def post(
    session: Session,
    admin_id: UUID,
    kind: StockType,
    key: str,
    data: StockRequest,
    as_of: date,
) -> tuple[StockTransactionResponse, bool]:
    for attempt in range(3):
        try:
            with catalog_write(session):
                transaction, created = post_in_transaction(
                    session,
                    admin_id,
                    kind,
                    key,
                    data,
                    as_of,
                )
                return StockTransactionResponse.model_validate(transaction), created
        except DBAPIError as error:
            if attempt == 2 or getattr(error.orig, "sqlstate", None) not in {
                "40001",
                "40P01",
            }:
                raise
    raise AssertionError("Stock posting retry loop exhausted")
