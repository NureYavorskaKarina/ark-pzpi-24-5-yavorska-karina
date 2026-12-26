"""Irrigation zones, their sensors and limits."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field, model_validator

from app.models.enums import SensorType, SoilType
from app.schemas.common import ApiModel, DocumentModel, ObjectIdStr
from app.schemas.users import TimeZone

Percent = Annotated[float, Field(ge=0, le=100)]
SensorCode = Annotated[str, Field(min_length=1, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")]


class MoistureRange(ApiModel):
    """Target range of volumetric soil moisture, %."""

    min: Percent
    max: Percent

    @model_validator(mode="after")
    def check_order(self) -> "MoistureRange":
        if self.min >= self.max:
            raise ValueError("min must be lower than max")
        return self


class Limits(ApiModel):
    """Upper bounds of a single watering run."""

    maxLiters: float = Field(gt=0, le=100_000)
    maxMinutes: int = Field(gt=0, le=24 * 60)


class SensorIn(ApiModel):
    code: SensorCode
    type: SensorType
    model: str | None = Field(default=None, max_length=60)


class SensorOut(BaseModel):
    code: str
    type: SensorType
    model: str | None = None
    installedAt: datetime | None = None
    calibratedAt: datetime | None = None


class ZoneCreate(ApiModel):
    name: str = Field(min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=500)
    soil: SoilType
    areaM2: float = Field(gt=0, le=1_000_000, description="Area, m²")
    rootDepthM: float = Field(default=0.3, gt=0, le=3, description="Root zone depth, m")
    moisture: MoistureRange
    limits: Limits
    nominalFlowLpm: float = Field(gt=0, le=10_000, description="Nominal valve flow, L/min")
    deviceId: ObjectIdStr | None = None
    valveChannel: int | None = Field(default=None, ge=1, le=16)
    timezone: TimeZone = "Europe/Kyiv"
    active: bool = True


class ZoneUpdate(ApiModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=500)
    soil: SoilType | None = None
    areaM2: float | None = Field(default=None, gt=0, le=1_000_000)
    rootDepthM: float | None = Field(default=None, gt=0, le=3)
    moisture: MoistureRange | None = None
    limits: Limits | None = None
    nominalFlowLpm: float | None = Field(default=None, gt=0, le=10_000)
    timezone: TimeZone | None = None
    active: bool | None = None


class DeviceBinding(ApiModel):
    """Bind a zone to a valve channel of a device, or unbind with nulls."""

    deviceId: ObjectIdStr | None
    valveChannel: int | None = Field(default=None, ge=1, le=16)

    @model_validator(mode="after")
    def check_pair(self) -> "DeviceBinding":
        if (self.deviceId is None) != (self.valveChannel is None):
            raise ValueError("deviceId and valveChannel must be set together")
        return self


class ZoneOut(DocumentModel):
    name: str
    description: str | None = None
    soil: SoilType
    areaM2: float
    rootDepthM: float
    moisture: MoistureRange
    limits: Limits
    nominalFlowLpm: float
    sensors: list[SensorOut]
    deviceId: str | None = None
    valveChannel: int | None = None
    timezone: str
    active: bool
    createdAt: datetime
