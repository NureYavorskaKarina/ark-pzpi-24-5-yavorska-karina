"""Watering schedules: a schedule may never exceed the limits of its zone."""

from bson import ObjectId
from pymongo.database import Database

from app.core.errors import BusinessRuleError
from app.db.client import parse_object_id
from app.repositories.base import Document
from app.repositories.entities import ScheduleRepository, ZoneRepository
from app.schemas.schedules import ScheduleCreate, ScheduleOut, ScheduleUpdate
from app.services.common import partial_changes


class ScheduleService:
    def __init__(self, db: Database) -> None:
        self.schedules = ScheduleRepository(db)
        self.zones = ZoneRepository(db)

    def find_all(
        self, zone_id: ObjectId | None, active: bool | None, day: int | None
    ) -> list[ScheduleOut]:
        query: Document = {}
        if zone_id is not None:
            query["zoneId"] = zone_id
        if active is not None:
            query["active"] = active
        if day is not None:
            query["days"] = day
        found = self.schedules.find(query, sort=[("startTime", 1), ("name", 1)])
        return [ScheduleOut.from_document(s) for s in found]

    def get(self, schedule_id: ObjectId) -> ScheduleOut:
        return ScheduleOut.from_document(self.schedules.get_or_raise(schedule_id))

    def create(self, data: ScheduleCreate, author: Document) -> ScheduleOut:
        zone = self.zones.get_or_raise(parse_object_id(data.zoneId))
        _check_against_limits(zone, data.planMinutes, data.planLiters)
        document = data.model_dump() | {
            "zoneId": zone["_id"],
            "days": sorted(set(data.days)),
            "createdBy": author["_id"],
        }
        return ScheduleOut.from_document(self.schedules.insert(document))

    def update(self, schedule_id: ObjectId, data: ScheduleUpdate) -> ScheduleOut:
        changes = partial_changes(data)
        current = self.schedules.get_or_raise(schedule_id)
        merged = current | changes
        zone = self.zones.get_or_raise(current["zoneId"])
        _check_against_limits(zone, merged["planMinutes"], merged["planLiters"])
        if "days" in changes:
            changes["days"] = sorted(set(changes["days"]))
        return ScheduleOut.from_document(self.schedules.update(schedule_id, changes))

    def delete(self, schedule_id: ObjectId) -> None:
        self.schedules.delete(schedule_id)


def _check_against_limits(zone: Document, plan_minutes: int, plan_liters: float) -> None:
    limits = zone["limits"]
    if plan_minutes > limits["maxMinutes"] or plan_liters > limits["maxLiters"]:
        raise BusinessRuleError(
            "exceeds_limits", max_minutes=limits["maxMinutes"], max_liters=limits["maxLiters"]
        )
