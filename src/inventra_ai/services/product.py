"""Product business operations."""

from uuid import UUID

from sqlalchemy.orm import Session

from inventra_ai.models import Product
from inventra_ai.repositories import (
    inventory_balance,
    product_batch,
    reorder_policy,
    stock_movement,
    supplier_product,
)
from inventra_ai.repositories import product as repository
from inventra_ai.repositories.orders import product_or_warehouse_has_open
from inventra_ai.schemas.product import ProductCreate, ProductResponse, ProductUpdate
from inventra_ai.services.catalog import CatalogConflict, CatalogNotFound, catalog_write
from inventra_ai.services.category import get_category


def get_product(session: Session, product_id: UUID, *, lock: bool = False) -> Product:
    return require_product(repository.get(session, product_id, lock=lock))


def require_product(product: Product | None) -> Product:
    if product is None:
        raise CatalogNotFound("Product not found")
    return product


def _validate_category(session: Session, category_id: UUID, is_active: bool) -> None:
    # Serialize active product writes with deactivation of the target category.
    category = get_category(session, category_id, lock=is_active)
    if is_active and not category.is_active:
        raise CatalogConflict("An active product requires an active category")


def create_product(session: Session, data: ProductCreate) -> ProductResponse:
    with catalog_write(session):
        _validate_category(session, data.category_id, data.is_active)
        product = repository.create(session, Product(**data.model_dump()))
        session.flush()
        return ProductResponse.model_validate(product)


def update_product(
    session: Session, product_id: UUID, data: ProductUpdate
) -> ProductResponse:
    with catalog_write(session):
        product = get_product(session, product_id, lock=True)
        category_id = (
            data.category_id if data.category_id is not None else product.category_id
        )
        is_active = data.is_active if data.is_active is not None else product.is_active
        if (
            (not is_active and product.is_active)
            or (
                data.unit_of_measure is not None
                and data.unit_of_measure != product.unit_of_measure
            )
        ) and product_or_warehouse_has_open(session, product_id=product_id):
            raise CatalogConflict(
                "Resolve the product's open orders before changing its status or unit"
            )
        if (
            product.is_active
            and not is_active
            and inventory_balance.has_stock(session, product_id=product_id)
        ):
            raise CatalogConflict(
                "Resolve physical stock before deactivating the product"
            )
        if (
            data.requires_expiry_tracking is True
            and not product.requires_expiry_tracking
            and inventory_balance.has_stock(
                session, product_id=product_id, batchless=True
            )
        ):
            raise CatalogConflict(
                "Resolve batchless stock before enabling expiry tracking"
            )
        if (
            data.unit_of_measure is not None
            and data.unit_of_measure != product.unit_of_measure
            and (
                stock_movement.exists_for_product(session, product_id)
                or reorder_policy.exists_for_product(session, product_id)
            )
        ):
            raise CatalogConflict(
                "The product unit is used in stock history or reorder policies"
            )
        if (
            product.is_active
            and not is_active
            and product_batch.has_active(session, product_id)
        ):
            raise CatalogConflict("Resolve the product's active batches first")
        if (
            data.requires_expiry_tracking is True
            and not product.requires_expiry_tracking
            and product_batch.has_missing_expiry(session, product_id)
        ):
            raise CatalogConflict(
                "Existing batches require expiry dates before enabling tracking"
            )
        if (
            product.is_active
            and not is_active
            and supplier_product.has_active(session, product_id=product_id)
        ):
            raise CatalogConflict(
                "Deactivate the product's active supplier mappings first"
            )
        if (
            data.unit_of_measure is not None
            and data.unit_of_measure != product.unit_of_measure
            and data.unit_of_measure not in supplier_product.FRACTIONAL_UNITS
            and supplier_product.has_fractional_quantity(session, product_id)
        ):
            raise CatalogConflict(
                "Supplier mapping quantities must be whole for this unit"
            )
        _validate_category(session, category_id, is_active)
        repository.update(product, data.model_dump(exclude_unset=True))
        session.flush()
        return ProductResponse.model_validate(product)
