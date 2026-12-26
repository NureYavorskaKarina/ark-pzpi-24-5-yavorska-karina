"""Database structure: collections, $jsonSchema validators and indexes.

The structure is applied by :func:`init_database`. It is idempotent: an existing
collection gets its validator updated, missing indexes are created.
"""

from pymongo import ASCENDING, DESCENDING, IndexModel
from pymongo.database import Database
from pymongo.errors import CollectionInvalid

from app.core.config import get_settings
from app.models.enums import (
    AlertCode,
    DeviceStatus,
    Role,
    SensorType,
    Severity,
    SoilType,
    Units,
    WateringStatus,
    WateringType,
    values,
)

NUMBER = {"bsonType": ["double", "int", "long"]}
DATE = {"bsonType": "date"}
OBJECT_ID = {"bsonType": "objectId"}
STRING = {"bsonType": "string"}


def _number(minimum: float | None = None, maximum: float | None = None) -> dict:
    rule = dict(NUMBER)
    if minimum is not None:
        rule["minimum"] = minimum
    if maximum is not None:
        rule["maximum"] = maximum
    return rule


def _object(required: list[str], properties: dict) -> dict:
    return {"bsonType": "object", "required": required, "properties": properties}


USERS = _object(
    ["username", "fullName", "role", "passwordHash", "locale", "units", "timezone", "createdAt"],
    {
        "username": STRING,
        "fullName": STRING,
        "email": {"bsonType": "string", "pattern": r"^[^@\s]+@[^@\s]+\.[^@\s]+$"},
        "role": {"enum": values(Role)},
        "passwordHash": STRING,
        "locale": {"enum": ["uk", "en"]},
        "units": {"enum": values(Units)},
        "timezone": STRING,
        "createdAt": DATE,
    },
)

SESSIONS = _object(
    ["userId", "tokenHash", "createdAt", "expiresAt"],
    {"userId": OBJECT_ID, "tokenHash": STRING, "createdAt": DATE, "expiresAt": DATE},
)

DEVICES = _object(
    ["serial", "name", "status", "tokenHash", "valveChannels", "createdAt"],
    {
        "serial": STRING,
        "name": STRING,
        "status": {"enum": values(DeviceStatus)},
        "tokenHash": STRING,
        "valveChannels": {"bsonType": "int", "minimum": 1, "maximum": 16},
        "levelSensorCode": STRING,
        "firmware": STRING,
        "lastSeenAt": DATE,
        "createdAt": DATE,
    },
)

SENSOR = _object(
    ["code", "type"],
    {
        "code": STRING,
        "type": {"enum": values(SensorType)},
        "model": STRING,
        "installedAt": DATE,
        "calibratedAt": DATE,
    },
)

ZONES = _object(
    [
        "name",
        "soil",
        "areaM2",
        "rootDepthM",
        "moisture",
        "limits",
        "nominalFlowLpm",
        "sensors",
        "timezone",
        "active",
        "createdAt",
    ],
    {
        "name": STRING,
        "description": STRING,
        "soil": {"enum": values(SoilType)},
        "areaM2": _number(minimum=0.1),
        "rootDepthM": _number(minimum=0.01, maximum=3),
        "moisture": _object(["min", "max"], {"min": _number(0, 100), "max": _number(0, 100)}),
        "limits": _object(
            ["maxLiters", "maxMinutes"],
            {"maxLiters": _number(minimum=0.1), "maxMinutes": {"bsonType": "int", "minimum": 1}},
        ),
        "nominalFlowLpm": _number(minimum=0.01),
        "sensors": {"bsonType": "array", "items": SENSOR},
        "deviceId": {"bsonType": ["objectId", "null"]},
        "valveChannel": {"bsonType": ["int", "null"], "minimum": 1},
        "timezone": STRING,
        "active": {"bsonType": "bool"},
        "createdAt": DATE,
    },
)

SCHEDULES = _object(
    ["zoneId", "name", "days", "startTime", "planMinutes", "planLiters", "active", "createdBy"],
    {
        "zoneId": OBJECT_ID,
        "name": STRING,
        "days": {"bsonType": "array", "items": {"bsonType": "int", "minimum": 0, "maximum": 6}},
        "startTime": {"bsonType": "string", "pattern": "^([01][0-9]|2[0-3]):[0-5][0-9]$"},
        "planMinutes": {"bsonType": "int", "minimum": 1},
        "planLiters": _number(minimum=0.1),
        "active": {"bsonType": "bool"},
        "createdBy": OBJECT_ID,
    },
)

LOG_ENTRY = _object(
    ["at", "event"],
    {"at": DATE, "event": STRING, "note": STRING, "actor": STRING},
)

WATERINGS = _object(
    ["zoneId", "type", "status", "planLiters", "planMinutes", "createdAt", "log"],
    {
        "zoneId": OBJECT_ID,
        "deviceId": {"bsonType": ["objectId", "null"]},
        "scheduleId": {"bsonType": ["objectId", "null"]},
        "type": {"enum": values(WateringType)},
        "status": {"enum": values(WateringStatus)},
        "createdBy": {"bsonType": ["objectId", "null"]},
        "createdAt": DATE,
        "planLiters": _number(minimum=0),
        "planMinutes": {"bsonType": "int", "minimum": 1},
        "usedLiters": _number(minimum=0),
        "sentAt": DATE,
        "startedAt": DATE,
        "finishedAt": DATE,
        "stopRequested": {"bsonType": "bool"},
        "reasonCode": STRING,
        "reason": STRING,
        "slot": STRING,
        "log": {"bsonType": "array", "items": LOG_ENTRY},
    },
)

TELEMETRY_PACKETS = _object(
    ["deviceId", "packetId", "receivedAt", "count"],
    {"deviceId": OBJECT_ID, "packetId": STRING, "receivedAt": DATE, "count": {"bsonType": "int"}},
)


ALERTS = _object(
    ["zoneId", "code", "severity", "at", "key", "acknowledged", "createdAt"],
    {
        "zoneId": OBJECT_ID,
        "code": {"enum": values(AlertCode)},
        "severity": {"enum": values(Severity)},
        "at": DATE,
        "key": STRING,
        "params": {"bsonType": "object"},
        "wateringId": {"bsonType": ["objectId", "null"]},
        "acknowledged": {"bsonType": "bool"},
        "acknowledgedBy": STRING,
        "createdAt": DATE,
    },
)

ZONE_DAILY = _object(
    ["zoneId", "day", "builtAt"],
    {
        "zoneId": OBJECT_ID,
        "day": {"bsonType": "string", "pattern": r"^\d{4}-\d{2}-\d{2}$"},
        "moistureAvg": {"bsonType": ["double", "int", "null"]},
        "moistureMin": {"bsonType": ["double", "int", "null"]},
        "moistureMax": {"bsonType": ["double", "int", "null"]},
        "readings": {"bsonType": "int"},
        "liters": NUMBER,
        "planLiters": NUMBER,
        "runs": {"bsonType": "int"},
        "builtAt": DATE,
    },
)

AUDIT_LOG = _object(
    ["at", "actor", "action"],
    {
        "at": DATE,
        "actor": STRING,
        "actorId": {"bsonType": ["objectId", "null"]},
        "action": STRING,
        "target": STRING,
        "details": {"bsonType": "object"},
    },
)


def _collections() -> dict[str, tuple[dict | None, list[IndexModel]]]:
    """Validator and indexes of every regular collection."""
    settings = get_settings()
    packet_ttl = settings.packet_ttl_days * 24 * 3600
    audit_ttl = settings.audit_ttl_days * 24 * 3600
    return {
        "users": (USERS, [IndexModel("username", unique=True)]),
        "sessions": (
            SESSIONS,
            [
                IndexModel("tokenHash", unique=True),
                # MongoDB removes a session automatically when it expires.
                IndexModel("expiresAt", expireAfterSeconds=0),
            ],
        ),
        "devices": (
            DEVICES,
            [
                IndexModel("serial", unique=True),
                IndexModel("tokenHash", unique=True),
            ],
        ),
        "zones": (
            ZONES,
            [
                IndexModel("name", unique=True),
                IndexModel(
                    "sensors.code",
                    unique=True,
                    partialFilterExpression={"sensors.code": {"$exists": True}},
                ),
                IndexModel(
                    [("deviceId", ASCENDING), ("valveChannel", ASCENDING)],
                    unique=True,
                    partialFilterExpression={"deviceId": {"$type": "objectId"}},
                ),
            ],
        ),
        "schedules": (SCHEDULES, [IndexModel([("zoneId", ASCENDING), ("active", ASCENDING)])]),
        "waterings": (
            WATERINGS,
            [
                IndexModel([("zoneId", ASCENDING), ("createdAt", DESCENDING)]),
                IndexModel([("deviceId", ASCENDING), ("status", ASCENDING)]),
                IndexModel("status"),
                # One command per schedule and local start time, even if the
                # scheduler runs twice in the same minute.
                IndexModel(
                    [("scheduleId", ASCENDING), ("slot", ASCENDING)],
                    unique=True,
                    partialFilterExpression={"slot": {"$type": "string"}},
                ),
            ],
        ),
        "alerts": (
            ALERTS,
            [
                IndexModel("key", unique=True),
                IndexModel([("acknowledged", ASCENDING), ("at", DESCENDING)]),
            ],
        ),
        "zone_daily": (
            ZONE_DAILY,
            [IndexModel([("zoneId", ASCENDING), ("day", ASCENDING)], unique=True)],
        ),
        "audit_log": (
            AUDIT_LOG,
            [
                IndexModel([("at", DESCENDING)]),
                IndexModel("actor"),
                IndexModel("at", name="audit_ttl", expireAfterSeconds=audit_ttl),
            ],
        ),
        # Runtime business settings: one document per group, no fixed schema.
        "settings": (None, []),
        "telemetry_packets": (
            TELEMETRY_PACKETS,
            [
                IndexModel([("deviceId", ASCENDING), ("packetId", ASCENDING)], unique=True),
                IndexModel("receivedAt", expireAfterSeconds=packet_ttl),
            ],
        ),
    }


def _ensure_readings(db: Database) -> None:
    """Time-series collection for telemetry; ``meta`` identifies the sensor."""
    if "readings" not in db.list_collection_names():
        db.create_collection(
            "readings",
            timeseries={"timeField": "time", "metaField": "meta", "granularity": "minutes"},
        )
    db.readings.create_index(
        [("meta.zoneId", ASCENDING), ("meta.type", ASCENDING), ("time", DESCENDING)]
    )
    db.readings.create_index(
        [("meta.deviceId", ASCENDING), ("meta.type", ASCENDING), ("time", DESCENDING)]
    )


def init_database(db: Database) -> list[str]:
    """Create collections, apply validators and indexes; return collection names."""
    for name, (validator, indexes) in _collections().items():
        schema = {"$jsonSchema": validator} if validator else {}
        try:
            db.create_collection(name, validator=schema)
        except CollectionInvalid:
            db.command("collMod", name, validator=schema)
        if indexes:
            db[name].create_indexes(indexes)
    _ensure_readings(db)
    return sorted(db.list_collection_names())
