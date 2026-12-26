"""Small helpers shared by services."""

from pydantic import BaseModel

from app.core.errors import AppError
from app.repositories.base import Document


def partial_changes(data: BaseModel) -> Document:
    """Fields present in a partial update (PATCH); an empty update is an error."""
    changes = data.model_dump(exclude_none=True)
    if not changes:
        raise AppError("nothing_to_update")
    return changes
