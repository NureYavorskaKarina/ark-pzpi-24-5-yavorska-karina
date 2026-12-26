"""Watering commands and their execution journal."""

from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import WateringStatus, WateringType
from app.schemas.common import ApiModel, DocumentModel, ObjectIdStr


class WateringCreate(ApiModel):
    """Manual launch approved by an operator."""

    zoneId: ObjectIdStr
    planLiters: float = Field(gt=0, le=100_000)
    planMinutes: int = Field(gt=0, le=24 * 60)
    note: str | None = Field(default=None, max_length=300)


class StopRequest(ApiModel):
    reason: str = Field(min_length=1, max_length=300)


class LogEntry(BaseModel):
    at: datetime
    event: str
    note: str | None = None
    actor: str | None = None


class WateringOut(DocumentModel):
    zoneId: str
    deviceId: str | None = None
    scheduleId: str | None = None
    type: WateringType
    status: WateringStatus
    createdBy: str | None = None
    createdAt: datetime
    planLiters: float
    planMinutes: int
    usedLiters: float | None = None
    sentAt: datetime | None = None
    startedAt: datetime | None = None
    finishedAt: datetime | None = None
    stopRequested: bool = False
    reasonCode: str | None = None
    reason: str | None = None
    log: list[LogEntry]
