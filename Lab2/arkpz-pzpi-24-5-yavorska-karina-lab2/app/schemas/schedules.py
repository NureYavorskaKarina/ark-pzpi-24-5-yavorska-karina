"""Watering schedules of zones."""

from typing import Annotated

from pydantic import Field

from app.schemas.common import ApiModel, DocumentModel, ObjectIdStr

WeekDay = Annotated[int, Field(ge=0, le=6, description="0 = Sunday ... 6 = Saturday")]
ClockTime = Annotated[str, Field(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$", examples=["06:30"])]


class ScheduleCreate(ApiModel):
    zoneId: ObjectIdStr
    name: str = Field(min_length=1, max_length=80)
    days: list[WeekDay] = Field(min_length=1, max_length=7)
    startTime: ClockTime
    planMinutes: int = Field(gt=0, le=24 * 60)
    planLiters: float = Field(gt=0, le=100_000)
    active: bool = True


class ScheduleUpdate(ApiModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    days: list[WeekDay] | None = Field(default=None, min_length=1, max_length=7)
    startTime: ClockTime | None = None
    planMinutes: int | None = Field(default=None, gt=0, le=24 * 60)
    planLiters: float | None = Field(default=None, gt=0, le=100_000)
    active: bool | None = None


class ScheduleOut(DocumentModel):
    zoneId: str
    name: str
    days: list[int]
    startTime: str
    planMinutes: int
    planLiters: float
    active: bool
    createdBy: str
