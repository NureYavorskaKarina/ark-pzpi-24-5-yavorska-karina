"""Fill an empty database with demo data for manual testing and the video.

Usage: ``python -m scripts.seed_demo``. The database is dropped first!
Prints the device token that the IoT client (or Swagger) should use.
"""

import random
from datetime import timedelta

from app.core.config import get_settings
from app.core.security import hash_password, new_token, token_digest, utc_now
from app.db.client import get_database
from app.db.schema import init_database
from app.models.enums import DeviceStatus, Role, Units, WateringStatus, WateringType

DEMO_USERS = [
    ("admin", "Яворська Каріна", Role.ADMIN, "admin12345"),
    ("operator1", "Олена Коваль", Role.OPERATOR, "operator123"),
    ("tech1", "Петро Бондар", Role.TECHNICIAN, "tech12345"),
    ("viewer1", "Ірина Мельник", Role.VIEWER, "viewer123"),
]

# name, soil, area m², moisture range, max litres, max minutes, nominal L/min
DEMO_ZONES = [
    ("Теплиця 1", "loam", 120, (35, 60), 400, 40, 12.0),
    ("Газон біля входу", "sand", 300, (25, 45), 900, 30, 35.0),
    ("Ягідник", "peat", 80, (40, 70), 300, 25, 14.0),
    ("Сад", "clay", 500, (30, 55), 1200, 60, 22.0),
]
DAYS_OF_HISTORY = 7
READINGS_PER_HOUR = 1


def _users(db, now) -> dict[str, object]:
    ids = {}
    for username, full_name, role, password in DEMO_USERS:
        ids[username] = db.users.insert_one(
            {
                "username": username,
                "fullName": full_name,
                "role": role,
                "email": f"{username}@aquazone.local",
                "passwordHash": hash_password(password),
                "locale": "uk",
                "units": Units.METRIC,
                "timezone": "Europe/Kyiv",
                "createdAt": now,
            }
        ).inserted_id
    return ids


def _device(db, now) -> tuple[object, str]:
    token = new_token()
    device_id = db.devices.insert_one(
        {
            "serial": "ESP32-0001",
            "name": "Вузол біля бака",
            "status": DeviceStatus.ACTIVE,
            "tokenHash": token_digest(token),
            "valveChannels": 4,
            "levelSensorCode": "TANK-1",
            "firmware": "1.0.0",
            "createdAt": now,
        }
    ).inserted_id
    return device_id, token


def _zones(db, device_id, now) -> list[dict]:
    zones = []
    for channel, (name, soil, area, (low, high), liters, minutes, flow) in enumerate(DEMO_ZONES, 1):
        zone = {
            "name": name,
            "soil": soil,
            "areaM2": area,
            "rootDepthM": 0.3,
            "moisture": {"min": low, "max": high},
            "limits": {"maxLiters": liters, "maxMinutes": minutes},
            "nominalFlowLpm": flow,
            "deviceId": device_id,
            "valveChannel": channel,
            "sensors": [
                {
                    "code": f"M-{channel}",
                    "type": "moisture",
                    "model": "Capacitive v1.2",
                    "installedAt": now,
                },
                {"code": f"F-{channel}", "type": "flow", "model": "YF-S201", "installedAt": now},
            ],
            "timezone": "Europe/Kyiv",
            "active": True,
            "createdAt": now,
        }
        zone["_id"] = db.zones.insert_one(zone).inserted_id
        zones.append(zone)
    return zones


def _schedules(db, zones, author_id) -> None:
    for zone in zones:
        limits = zone["limits"]
        db.schedules.insert_one(
            {
                "zoneId": zone["_id"],
                "name": f"{zone['name']}: ранковий",
                "days": [1, 3, 5],
                "startTime": "06:00",
                "planMinutes": limits["maxMinutes"] // 2,
                "planLiters": float(limits["maxLiters"] // 2),
                "active": True,
                "createdBy": author_id,
            }
        )


def _history(db, zones, device_id, operator_id, now, rng: random.Random) -> None:
    """A week of hourly moisture and tank level readings plus daily waterings."""
    start = now - timedelta(days=DAYS_OF_HISTORY)
    readings = []
    for hour in range(DAYS_OF_HISTORY * 24 * READINGS_PER_HOUR + 1):
        moment = start + timedelta(hours=hour)
        readings.append(
            {
                "time": moment,
                "meta": {"deviceId": device_id, "code": "TANK-1", "type": "level"},
                "value": round(85 - 30 * (hour % 48) / 48 + rng.uniform(-1, 1), 1),
            }
        )
        for index, zone in enumerate(zones, 1):
            base = sum(zone["moisture"].values()) / 2
            readings.append(
                {
                    "time": moment,
                    "meta": {
                        "deviceId": device_id,
                        "zoneId": zone["_id"],
                        "code": f"M-{index}",
                        "type": "moisture",
                    },
                    # Soil dries during the day and gets wet after the 06:00 run.
                    "value": round(base - 8 * (((hour - 7) % 24) / 24) + rng.uniform(-1, 1), 1),
                }
            )
    db.readings.insert_many(readings)
    _demo_anomalies(db, zones, device_id, now)

    for day in range(DAYS_OF_HISTORY):
        for zone in zones:
            begin = start + timedelta(days=day, hours=6)
            plan = float(zone["limits"]["maxLiters"] // 2)
            used = round(plan * rng.uniform(0.85, 1.12), 1)
            db.waterings.insert_one(
                {
                    "zoneId": zone["_id"],
                    "deviceId": device_id,
                    "scheduleId": None,
                    "type": WateringType.MANUAL,
                    "status": WateringStatus.DONE,
                    "createdBy": operator_id,
                    "createdAt": begin - timedelta(minutes=5),
                    "planLiters": plan,
                    "planMinutes": zone["limits"]["maxMinutes"] // 2,
                    "usedLiters": used,
                    "sentAt": begin - timedelta(minutes=1),
                    "startedAt": begin,
                    "finishedAt": begin + timedelta(minutes=20),
                    "log": [
                        {
                            "at": begin - timedelta(minutes=5),
                            "event": "created",
                            "actor": "operator1",
                        },
                        {"at": begin - timedelta(minutes=1), "event": "sent", "actor": "device"},
                        {"at": begin, "event": "started", "actor": "device"},
                        {
                            "at": begin + timedelta(minutes=20),
                            "event": "finished",
                            "actor": "device",
                        },
                    ],
                }
            )


def _demo_anomalies(db, zones, device_id, now) -> None:
    """Situations for the video: a leak in zone 2 and a dry zone 3."""
    lawn, berries = zones[1], zones[2]
    leak_time = now - timedelta(hours=3)
    db.readings.insert_many(
        [
            {
                "time": leak_time + timedelta(minutes=10 * step),
                "meta": {
                    "deviceId": device_id,
                    "zoneId": lawn["_id"],
                    "code": "F-2",
                    "type": "flow",
                },
                "value": 1.8,
            }
            for step in range(3)
        ]
    )
    # The berry zone dried out during the last hours: the recommendation says "water".
    db.readings.delete_many(
        {"meta.zoneId": berries["_id"], "time": {"$gte": now - timedelta(hours=6)}}
    )
    db.readings.insert_many(
        [
            {
                "time": now - timedelta(hours=5 - step),
                "meta": {
                    "deviceId": device_id,
                    "zoneId": berries["_id"],
                    "code": "M-3",
                    "type": "moisture",
                },
                "value": value,
            }
            for step, value in enumerate([42.0, 40.5, 39.0, 37.8, 36.5, 35.2])
        ]
    )


def main() -> None:
    db = get_database()
    db.client.drop_database(get_settings().db_name)
    init_database(db)
    now = utc_now()
    rng = random.Random(42)
    users = _users(db, now)
    device_id, token = _device(db, now)
    zones = _zones(db, device_id, now)
    _schedules(db, zones, users["operator1"])
    _history(db, zones, device_id, users["operator1"], now, rng)
    # The last run of the garden delivered too little water: a clog for the demo.
    garden = zones[3]
    last = db.waterings.find_one({"zoneId": garden["_id"]}, sort=[("startedAt", -1)])
    db.waterings.update_one({"_id": last["_id"]}, {"$set": {"usedLiters": 180.0}})
    print("Demo data created.")
    print("Users: " + ", ".join(f"{u}/{p}" for u, _, _, p in DEMO_USERS))
    print(f"Device ESP32-0001 token: {token}")


if __name__ == "__main__":
    main()
