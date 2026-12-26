"""Irrigation zones, their sensors and binding to device valve channels."""

from bson import ObjectId
from pymongo.database import Database

from app.core.errors import BusinessRuleError, ConflictError
from app.core.localization import COLLATIONS
from app.core.security import utc_now
from app.db.client import parse_object_id
from app.models.enums import SoilType
from app.repositories.base import Document
from app.repositories.entities import (
    DeviceRepository,
    ScheduleRepository,
    WateringRepository,
    ZoneRepository,
)
from app.schemas.zones import DeviceBinding, SensorIn, ZoneCreate, ZoneOut, ZoneUpdate
from app.services.common import partial_changes


class ZoneService:
    def __init__(self, db: Database) -> None:
        self.zones = ZoneRepository(db)
        self.devices = DeviceRepository(db)
        self.schedules = ScheduleRepository(db)
        self.waterings = WateringRepository(db)

    def find_all(
        self,
        active: bool | None,
        soil: list[SoilType] | None,
        device_id: ObjectId | None,
        locale: str = "uk",
    ) -> list[ZoneOut]:
        query: Document = {}
        if active is not None:
            query["active"] = active
        if soil:
            query["soil"] = {"$in": soil}
        if device_id is not None:
            query["deviceId"] = device_id
        found = self.zones.find(query, sort=[("name", 1)], collation=COLLATIONS[locale])
        return [ZoneOut.from_document(z) for z in found]

    def get(self, zone_id: ObjectId) -> ZoneOut:
        return ZoneOut.from_document(self.zones.get_or_raise(zone_id))

    def create(self, data: ZoneCreate) -> ZoneOut:
        document = data.model_dump(exclude_none=True, exclude={"deviceId", "valveChannel"})
        binding = DeviceBinding(deviceId=data.deviceId, valveChannel=data.valveChannel)
        document |= self._binding_fields(binding, zone_id=None) | {
            "sensors": [],
            "createdAt": utc_now(),
        }
        return ZoneOut.from_document(self.zones.insert(document))

    def update(self, zone_id: ObjectId, data: ZoneUpdate) -> ZoneOut:
        return ZoneOut.from_document(self.zones.update(zone_id, partial_changes(data)))

    def bind_device(self, zone_id: ObjectId, binding: DeviceBinding) -> ZoneOut:
        self.zones.get_or_raise(zone_id)
        return ZoneOut.from_document(
            self.zones.update(zone_id, self._binding_fields(binding, zone_id))
        )

    def delete(self, zone_id: ObjectId) -> None:
        """A zone with a journal is kept for reports; it can only be deactivated."""
        if self.waterings.exists({"zoneId": zone_id}):
            raise ConflictError("zone_has_history")
        self.zones.delete(zone_id)
        self.schedules.delete_for_zone(zone_id)

    def add_sensor(self, zone_id: ObjectId, data: SensorIn) -> ZoneOut:
        if self.zones.exists({"sensors.code": data.code}):
            raise ConflictError("sensor_exists", sensor=data.code)
        sensor = data.model_dump(exclude_none=True) | {"installedAt": utc_now()}
        self.zones.get_or_raise(zone_id)
        return ZoneOut.from_document(self.zones.add_sensor(zone_id, sensor))

    def remove_sensor(self, zone_id: ObjectId, code: str) -> ZoneOut:
        return ZoneOut.from_document(self.zones.remove_sensor(zone_id, code))

    def _binding_fields(self, binding: DeviceBinding, zone_id: ObjectId | None) -> Document:
        """Validate that the device exists and has the requested channel."""
        if binding.deviceId is None:
            return {"deviceId": None, "valveChannel": None}
        device_id = parse_object_id(binding.deviceId)
        device = self.devices.get_or_raise(device_id)
        if binding.valveChannel > device["valveChannels"]:
            raise BusinessRuleError(
                "channel_out_of_range", channel=binding.valveChannel, total=device["valveChannels"]
            )
        taken_query = {"deviceId": device_id, "valveChannel": binding.valveChannel}
        if zone_id is not None:
            taken_query["_id"] = {"$ne": zone_id}
        if self.zones.exists(taken_query):
            raise ConflictError("channel_taken", channel=binding.valveChannel)
        return {"deviceId": device_id, "valveChannel": binding.valveChannel}
