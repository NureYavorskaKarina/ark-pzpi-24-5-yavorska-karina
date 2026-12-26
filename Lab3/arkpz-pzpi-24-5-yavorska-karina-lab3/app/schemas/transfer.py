"""File formats of configuration export and import."""

from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import SoilType
from app.schemas.schedules import ClockTime, WeekDay
from app.schemas.settings import BusinessSettings
from app.schemas.zones import Limits, MoistureRange, SensorIn

CONFIG_FORMAT = "aquazone-config"


class ConfigDevice(BaseModel):
    serial: str
    name: str
    valveChannels: int = Field(ge=1, le=16)
    levelSensorCode: str | None = None


class ConfigZone(BaseModel):
    """A zone refers to its device by serial number, not by database id."""

    name: str = Field(min_length=1, max_length=80)
    description: str | None = None
    soil: SoilType
    areaM2: float = Field(gt=0)
    rootDepthM: float = Field(gt=0, le=3)
    moisture: MoistureRange
    limits: Limits
    nominalFlowLpm: float = Field(gt=0)
    sensors: list[SensorIn] = Field(default_factory=list)
    deviceSerial: str | None = None
    valveChannel: int | None = Field(default=None, ge=1, le=16)
    timezone: str = "Europe/Kyiv"
    active: bool = True


class ConfigSchedule(BaseModel):
    zone: str
    name: str = Field(min_length=1, max_length=80)
    days: list[WeekDay] = Field(min_length=1, max_length=7)
    startTime: ClockTime
    planMinutes: int = Field(gt=0)
    planLiters: float = Field(gt=0)
    active: bool = True


class ConfigFile(BaseModel):
    format: str = Field(pattern=f"^{CONFIG_FORMAT}$")
    version: int = Field(ge=1, le=1)
    exportedAt: datetime | None = None
    settings: BusinessSettings | None = None
    devices: list[ConfigDevice] = Field(default_factory=list)
    zones: list[ConfigZone] = Field(default_factory=list)
    schedules: list[ConfigSchedule] = Field(default_factory=list)
