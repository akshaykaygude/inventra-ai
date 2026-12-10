"""Order eligible batch master records using first expired, first out."""

from datetime import date
from uuid import UUID

from sqlalchemy.orm import Session

from inventra_ai.repositories.product_batch import fefo_candidates
from inventra_ai.schemas.expiry import FEFOCandidateResponse, FEFOResponse
from inventra_ai.services.product import get_product
from inventra_ai.services.product_batch import batch_projection


def list_candidates(
    session: Session, product_id: UUID, as_of: date, limit: int
) -> FEFOResponse:
    get_product(session, product_id)
    rows = fefo_candidates(session, product_id, as_of, limit)
    return FEFOResponse(
        as_of_date=as_of,
        product_id=product_id,
        items=[
            FEFOCandidateResponse.model_validate(
                batch_projection(batch, as_of, expiry, days).model_dump()
            )
            for batch, expiry, days in rows
        ],
    )
