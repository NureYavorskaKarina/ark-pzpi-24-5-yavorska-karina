"""Helpers shared by request and response models."""

from datetime import datetime
from typing import Annotated, Any, Self

from bson import ObjectId
from pydantic import BaseModel, ConfigDict, Field

ObjectIdStr = Annotated[
    str, Field(pattern=r"^[0-9a-f]{24}$", examples=["665f1c2ab3d4e5f6a7b8c9d0"])
]


def to_plain(value: Any) -> Any:
    """Recursively convert BSON values (ObjectId) into JSON-friendly ones."""
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, list):
        return [to_plain(item) for item in value]
    if isinstance(value, dict):
        return {key: to_plain(item) for key, item in value.items()}
    return value


class ApiModel(BaseModel):
    """Base request model: unknown fields are rejected."""

    model_config = ConfigDict(extra="forbid")


class DocumentModel(BaseModel):
    """Base response model built from a MongoDB document (``_id`` → ``id``)."""

    model_config = ConfigDict(extra="ignore")

    id: str

    @classmethod
    def from_document(cls, document: dict) -> Self:
        plain = to_plain(document)
        plain["id"] = plain.pop("_id")
        return cls.model_validate(plain)


class CountResult(BaseModel):
    matched: int
    modified: int


class TimeRange(BaseModel):
    """Optional half-open period ``[dateFrom, dateTo)``."""

    dateFrom: datetime | None = None
    dateTo: datetime | None = None

    def as_query(self) -> dict:
        condition: dict = {}
        if self.dateFrom:
            condition["$gte"] = self.dateFrom
        if self.dateTo:
            condition["$lt"] = self.dateTo
        return condition
