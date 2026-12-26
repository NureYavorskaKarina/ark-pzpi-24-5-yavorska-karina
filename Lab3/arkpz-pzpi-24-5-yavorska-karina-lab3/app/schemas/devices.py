"""IoT devices (ESP32 nodes), telemetry packets and device-side command flow."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.models.enums import DeviceStatus, SensorType
from app.schemas.common import ApiModel, DocumentModel
from app.schemas.zones import SensorCode


class DeviceCreate(ApiModel):
    serial: str = Field(min_length=4, max_length=40, pattern=r"^[A-Za-z0-9-]+$")
    name: str = Field(min_length=1, max_length=80)
    valveChannels: int = Field(default=4, ge=1, le=16)
    levelSensorCode: SensorCode | None = None


class DeviceUpdate(ApiModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    status: DeviceStatus | None = None
    levelSensorCode: SensorCode | None = None


class DeviceOut(DocumentModel):
    serial: str
    name: str
    status: DeviceStatus
    valveChannels: int
    levelSensorCode: str | None = None
    firmware: str | None = None
    lastSeenAt: datetime | None = None
    createdAt: datetime


class DeviceWithToken(BaseModel):
    """Returned once, right after registration or token rotation."""

    device: DeviceOut
    deviceToken: str


class ReadingIn(ApiModel):
    code: SensorCode
    type: SensorType
    value: float = Field(allow_inf_nan=False)
    time: datetime | None = None

    @model_validator(mode="after")
    def check_range(self) -> "ReadingIn":
        if self.type in (SensorType.MOISTURE, SensorType.LEVEL) and not 0 <= self.value <= 100:
            raise ValueError(f"{self.type} must be within 0..100 %")
        if self.type == SensorType.FLOW and self.value < 0:
            raise ValueError("flow cannot be negative")
        return self


class TelemetryPacket(ApiModel):
    """A batch of readings; ``packetId`` makes repeated delivery harmless."""

    packetId: str = Field(min_length=1, max_length=64)
    firmware: str | None = Field(default=None, max_length=32)
    readings: list[ReadingIn] = Field(min_length=1)


class TelemetryResult(BaseModel):
    accepted: int
    duplicate: bool


class DeviceCommand(BaseModel):
    """What the device needs to execute a watering."""

    commandId: str
    zoneId: str
    valveChannel: int
    planLiters: float
    planMinutes: int


class DevicePoll(BaseModel):
    """Answer to a device poll: one command to start and commands to stop."""

    start: DeviceCommand | None
    stop: list[str]
    serverTime: datetime


class CommandAck(ApiModel):
    """Report from the device about the execution of a command."""

    event: Literal["started", "finished", "stopped", "failed"]
    usedLiters: float | None = Field(default=None, ge=0, le=100_000)
    note: str | None = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def check_volume(self) -> "CommandAck":
        if self.event in ("finished", "stopped") and self.usedLiters is None:
            raise ValueError("usedLiters is required when the watering ends")
        return self


class LocalWateringReport(ApiModel):
    """A run the device started on its own (offline autonomy or a technician test)."""

    moistureCode: SensorCode
    planLiters: float = Field(ge=0, le=100_000)
    planMinutes: int = Field(ge=0, le=24 * 60)
    usedLiters: float = Field(ge=0, le=100_000)
    durationS: int = Field(ge=0, le=24 * 3600)
    result: Literal["finished", "stopped", "failed"]
    startedAt: datetime | None = None
    note: str | None = Field(default=None, max_length=300)


class ReadingOut(BaseModel):
    time: datetime
    deviceId: str
    zoneId: str | None = None
    code: str
    type: SensorType
    value: float
