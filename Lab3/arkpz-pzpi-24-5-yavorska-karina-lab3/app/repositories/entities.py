"""Repositories of concrete collections with their specific queries."""

from datetime import datetime

from bson import ObjectId
from pymongo import ReturnDocument

from app.models.enums import (
    ACTIVE_WATERING_STATUSES,
    FINISHED_WATERING_STATUSES,
    SensorType,
    WateringStatus,
)
from app.repositories.base import BaseRepository, Document


class UserRepository(BaseRepository):
    collection_name = "users"
    entity_name = "user"

    def by_username(self, username: str) -> Document | None:
        return self.collection.find_one({"username": username})


class SessionRepository(BaseRepository):
    collection_name = "sessions"
    entity_name = "session"

    def active_by_digest(self, token_hash: str, now: datetime) -> Document | None:
        """Session with this token digest that has not expired yet."""
        return self.collection.find_one({"tokenHash": token_hash, "expiresAt": {"$gt": now}})

    def delete_by_digest(self, token_hash: str) -> None:
        self.collection.delete_one({"tokenHash": token_hash})

    def delete_for_user(self, user_id: ObjectId) -> None:
        self.collection.delete_many({"userId": user_id})


class DeviceRepository(BaseRepository):
    collection_name = "devices"
    entity_name = "device"

    def by_token_digest(self, token_hash: str) -> Document | None:
        return self.collection.find_one({"tokenHash": token_hash})

    def touch(self, device_id: ObjectId, seen_at: datetime) -> None:
        """Remember when the device contacted the server for the last time."""
        self.collection.update_one({"_id": device_id}, {"$set": {"lastSeenAt": seen_at}})


class ZoneRepository(BaseRepository):
    collection_name = "zones"
    entity_name = "zone"

    def for_device(self, device_id: ObjectId) -> list[Document]:
        return self.find({"deviceId": device_id}, sort=[("valveChannel", 1)])

    def add_sensor(self, zone_id: ObjectId, sensor: Document) -> Document:
        return self.update_raw({"_id": zone_id}, {"$push": {"sensors": sensor}})

    def remove_sensor(self, zone_id: ObjectId, code: str) -> Document:
        """Remove a sensor; 404 if the zone has no sensor with this code."""
        return self.update_raw(
            {"_id": zone_id, "sensors.code": code}, {"$pull": {"sensors": {"code": code}}}
        )

    def sensor_owner(self, device_id: ObjectId, code: str) -> Document | None:
        """Zone of the device that has a sensor with this code."""
        return self.collection.find_one({"deviceId": device_id, "sensors.code": code})


class ScheduleRepository(BaseRepository):
    collection_name = "schedules"
    entity_name = "schedule"

    def delete_for_zone(self, zone_id: ObjectId) -> None:
        self.collection.delete_many({"zoneId": zone_id})


class WateringRepository(BaseRepository):
    collection_name = "waterings"
    entity_name = "watering"

    def has_active_in_zone(self, zone_id: ObjectId) -> bool:
        return self.exists({"zoneId": zone_id, "status": {"$in": list(ACTIVE_WATERING_STATUSES)}})

    def has_running_on_device(self, device_id: ObjectId) -> bool:
        """The pump of a device is busy while any of its commands is sent or running."""
        busy = [WateringStatus.SENT, WateringStatus.RUNNING]
        return self.exists({"deviceId": device_id, "status": {"$in": busy}})

    def transition(
        self,
        watering_id: ObjectId,
        allowed_from: list[WateringStatus],
        changes: Document,
        log_entry: Document,
    ) -> Document | None:
        """Atomically change the state if the current one is allowed.

        The status condition is part of the filter, so two concurrent requests
        cannot move the same command twice. ``None`` means the state did not match.
        """
        return self.collection.find_one_and_update(
            {"_id": watering_id, "status": {"$in": list(allowed_from)}},
            {"$set": changes, "$push": {"log": log_entry}},
            return_document=ReturnDocument.AFTER,
        )

    def finished_in_zone(self, zone_id: ObjectId, since: datetime) -> list[Document]:
        """Completed runs of a zone that started after ``since``, oldest first."""
        return self.find(
            {
                "zoneId": zone_id,
                "status": {"$in": list(FINISHED_WATERING_STATUSES)},
                "startedAt": {"$gte": since},
                "finishedAt": {"$exists": True},
            },
            sort=[("startedAt", 1)],
        )

    def next_pending_for_device(self, device_id: ObjectId) -> Document | None:
        """The oldest command that the device has not received yet."""
        return self.collection.find_one(
            {"deviceId": device_id, "status": WateringStatus.PENDING}, sort=[("createdAt", 1)]
        )


class ReadingRepository(BaseRepository):
    collection_name = "readings"
    entity_name = "reading"

    def insert_many(self, readings: list[Document]) -> int:
        if not readings:
            return 0
        return len(self.collection.insert_many(readings, ordered=False).inserted_ids)

    def latest(self, device_id: ObjectId, sensor_type: SensorType) -> Document | None:
        """The most recent reading of a given type from a device."""
        return self.collection.find_one(
            {"meta.deviceId": device_id, "meta.type": sensor_type}, sort=[("time", -1)]
        )

    def series(
        self,
        zone_id: ObjectId,
        sensor_type: SensorType,
        since: datetime,
        until: datetime | None = None,
    ) -> list[tuple[datetime, float]]:
        """Pairs (time, value) of a zone in chronological order.

        Several sensors of one type in a zone are averaged per timestamp.
        """
        period: Document = {"$gte": since}
        if until is not None:
            period["$lte"] = until
        pipeline = [
            {"$match": {"meta.zoneId": zone_id, "meta.type": sensor_type, "time": period}},
            {"$group": {"_id": "$time", "value": {"$avg": "$value"}}},
            {"$sort": {"_id": 1}},
        ]
        return [(row["_id"], row["value"]) for row in self.collection.aggregate(pipeline)]


class TelemetryPacketRepository(BaseRepository):
    collection_name = "telemetry_packets"
    entity_name = "telemetry packet"


class AlertRepository(BaseRepository):
    collection_name = "alerts"
    entity_name = "alert"

    def upsert(self, alert: Document) -> bool:
        """Insert the alert once; ``True`` if it is new (``key`` is unique)."""
        result = self.collection.update_one(
            {"key": alert["key"]}, {"$setOnInsert": alert}, upsert=True
        )
        return result.upserted_id is not None


class AuditRepository(BaseRepository):
    collection_name = "audit_log"
    entity_name = "audit record"
