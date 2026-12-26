"""Enumerations shared by schemas, services and database validators."""

from enum import StrEnum


class Role(StrEnum):
    """User roles, from the most to the least privileged."""

    ADMIN = "admin"
    OPERATOR = "operator"
    TECHNICIAN = "technician"
    VIEWER = "viewer"


class SoilType(StrEnum):
    SAND = "sand"
    LOAM = "loam"
    CLAY = "clay"
    PEAT = "peat"


class SensorType(StrEnum):
    MOISTURE = "moisture"
    FLOW = "flow"
    LEVEL = "level"


class DeviceStatus(StrEnum):
    ACTIVE = "active"
    DISABLED = "disabled"


class WateringType(StrEnum):
    SCHEDULED = "scheduled"
    MANUAL = "manual"
    AUTO = "auto"
    LOCAL = "local"  # started by the device itself while the server was unreachable


class WateringStatus(StrEnum):
    """Life cycle: pending → sent → running → done | stopped; rejected; cancelled."""

    PENDING = "pending"
    SENT = "sent"
    RUNNING = "running"
    DONE = "done"
    STOPPED = "stopped"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


# A zone or a pump is busy while a command is in one of these states.
ACTIVE_WATERING_STATUSES = (WateringStatus.PENDING, WateringStatus.SENT, WateringStatus.RUNNING)
FINISHED_WATERING_STATUSES = (WateringStatus.DONE, WateringStatus.STOPPED)


class AlertCode(StrEnum):
    LEAK = "leak"
    CLOG = "clog"
    SENSOR_FAULT = "sensor_fault"
    STUCK_SENSOR = "stuck_sensor"


class Severity(StrEnum):
    WARNING = "warning"
    CRITICAL = "critical"


class Units(StrEnum):
    METRIC = "metric"
    IMPERIAL = "imperial"


def values(enum_type: type[StrEnum]) -> list[str]:
    """List of string values of an enumeration (for $jsonSchema ``enum``)."""
    return [member.value for member in enum_type]
