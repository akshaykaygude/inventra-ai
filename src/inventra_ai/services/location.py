"""Validate the merged state of a location before updating it."""

from pydantic import ValidationError

from inventra_ai.models.location import LocationFields
from inventra_ai.schemas.location import LocationCreate


class LocationInvalid(ValueError):
    """An update would leave invalid location configuration."""


def validate_update(
    record: LocationFields, changes: dict[str, object], schema: type[LocationCreate]
) -> None:
    values = {field: getattr(record, field) for field in schema.model_fields}
    try:
        schema.model_validate(values | changes)
    except ValidationError as error:
        raise LocationInvalid(error.errors()[0]["msg"]) from None
