"""Export and import of configuration (JSON) and telemetry (CSV).

Configuration covers business settings, devices (without tokens), zones and
schedules. Zones and devices are matched by natural keys: zone name and device
serial; schedules by zone name and schedule name. Import therefore updates
existing records instead of creating copies, and the same file can be
imported twice. Devices are never created by import because a device needs a
token that only registration issues.
"""

import csv
import io
from collections.abc import Iterator
from datetime import datetime

from bson import ObjectId
from pydantic import ValidationError
from pymongo.database import Database

from app.core.security import utc_now
from app.models.enums import SensorType
from app.repositories.base import Document
from app.repositories.entities import (
    DeviceRepository,
    ReadingRepository,
    ScheduleRepository,
    ZoneRepository,
)
from app.schemas.admin import CsvImportResult, ImportResult
from app.schemas.common import TimeRange
from app.schemas.transfer import CONFIG_FORMAT, ConfigFile, ConfigZone
from app.services.settings_service import SettingsService

CSV_HEADER = ["time", "deviceSerial", "zone", "code", "type", "value"]
MAX_REPORTED_ERRORS = 20


class TransferService:
    def __init__(self, db: Database) -> None:
        self.db = db
        self.devices = DeviceRepository(db)
        self.zones = ZoneRepository(db)
        self.schedules = ScheduleRepository(db)
        self.readings = ReadingRepository(db)
        self.settings = SettingsService(db)

    # ------------------------------------------------------------ configuration

    def export_config(self) -> dict:
        devices = self.devices.find(sort=[("serial", 1)])
        serial_of = {device["_id"]: device["serial"] for device in devices}
        zones = self.zones.find(sort=[("name", 1)])
        name_of = {zone["_id"]: zone["name"] for zone in zones}
        return {
            "format": CONFIG_FORMAT,
            "version": 1,
            "exportedAt": utc_now().isoformat(),
            "settings": self.settings.get().model_dump(),
            "devices": [
                {
                    key: device.get(key)
                    for key in ("serial", "name", "valveChannels", "levelSensorCode")
                }
                for device in devices
            ],
            "zones": [_zone_for_export(zone, serial_of) for zone in zones],
            "schedules": [
                {
                    "zone": name_of.get(schedule["zoneId"], "?"),
                    **{
                        key: schedule[key]
                        for key in (
                            "name",
                            "days",
                            "startTime",
                            "planMinutes",
                            "planLiters",
                            "active",
                        )
                    },
                }
                for schedule in self.schedules.find(sort=[("name", 1)])
            ],
        }

    def import_config(self, raw: dict, author: Document) -> ImportResult:
        try:
            config = ConfigFile.model_validate(raw)
        except ValidationError as error:
            return ImportResult(
                errors=[_short(item) for item in error.errors()[:MAX_REPORTED_ERRORS]]
            )
        result = ImportResult()
        if config.settings is not None:
            self.settings.replace(config.settings.model_dump())
            result.settingsApplied = True
        device_ids = {device["serial"]: device["_id"] for device in self.devices.find()}
        for zone in config.zones:
            self._import_zone(zone, device_ids, result)
        zone_ids = {zone["name"]: zone["_id"] for zone in self.zones.find()}
        for schedule in config.schedules:
            zone_id = zone_ids.get(schedule.zone)
            if zone_id is None:
                result.errors.append(f"schedule '{schedule.name}': unknown zone '{schedule.zone}'")
                continue
            fields = schedule.model_dump(exclude={"zone"}) | {"zoneId": zone_id}
            fields["days"] = sorted(set(fields["days"]))
            existing = self.schedules.collection.find_one(
                {"zoneId": zone_id, "name": schedule.name}
            )
            if existing:
                self.schedules.update(existing["_id"], fields)
                result.schedulesUpdated += 1
            else:
                self.schedules.insert(fields | {"createdBy": author["_id"]})
                result.schedulesCreated += 1
        return result

    def _import_zone(self, zone: ConfigZone, device_ids: dict, result: ImportResult) -> None:
        fields = zone.model_dump(exclude={"deviceSerial"}, exclude_none=True)
        fields["sensors"] = [sensor.model_dump(exclude_none=True) for sensor in zone.sensors]
        fields["deviceId"], fields["valveChannel"] = None, None
        if zone.deviceSerial:
            if zone.deviceSerial in device_ids:
                fields["deviceId"] = device_ids[zone.deviceSerial]
                fields["valveChannel"] = zone.valveChannel
            else:
                result.errors.append(
                    f"zone '{zone.name}': unknown device '{zone.deviceSerial}', left unbound"
                )
        existing = self.zones.collection.find_one({"name": zone.name})
        if existing:
            self.zones.update(existing["_id"], fields)
            result.zonesUpdated += 1
        else:
            self.zones.insert(fields | {"createdAt": utc_now()})
            result.zonesCreated += 1

    # ------------------------------------------------------------ telemetry CSV

    def export_readings_csv(self, zone_id: ObjectId | None, period: TimeRange) -> Iterator[str]:
        """CSV lines, newest last; streamed so that big exports do not fill memory."""
        serial_of = {device["_id"]: device["serial"] for device in self.devices.find()}
        name_of = {zone["_id"]: zone["name"] for zone in self.zones.find()}
        query: Document = {}
        if zone_id is not None:
            query["meta.zoneId"] = zone_id
        if period.as_query():
            query["time"] = period.as_query()
        yield _csv_line(CSV_HEADER)
        for reading in self.readings.collection.find(query).sort("time", 1):
            meta = reading["meta"]
            yield _csv_line(
                [
                    reading["time"].isoformat(),
                    serial_of.get(meta.get("deviceId"), ""),
                    name_of.get(meta.get("zoneId"), ""),
                    meta.get("code", ""),
                    meta.get("type", ""),
                    reading["value"],
                ]
            )

    def import_readings_csv(self, text: str) -> CsvImportResult:
        """Load readings exported from another installation or a data logger."""
        devices = {device["serial"]: device for device in self.devices.find()}
        reader = csv.DictReader(io.StringIO(text))
        documents, errors, skipped = [], [], 0
        for line_number, row in enumerate(reader, start=2):
            try:
                documents.append(self._reading_from_row(row, devices))
            except (KeyError, ValueError) as error:
                skipped += 1
                if len(errors) < MAX_REPORTED_ERRORS:
                    errors.append(f"line {line_number}: {error}")
        accepted = self.readings.insert_many(documents)
        return CsvImportResult(accepted=accepted, skipped=skipped, errors=errors)

    def _reading_from_row(self, row: dict, devices: dict) -> Document:
        device = devices.get(row["deviceSerial"])
        if device is None:
            raise ValueError(f"unknown device '{row['deviceSerial']}'")
        sensor_type = SensorType(row["type"])
        value = float(row["value"])
        if sensor_type != SensorType.FLOW and not 0 <= value <= 100:
            raise ValueError(f"value {value} is out of 0..100")
        moment = datetime.fromisoformat(row["time"])
        if moment.tzinfo is None:
            raise ValueError("time must contain a UTC offset")
        meta: Document = {"deviceId": device["_id"], "code": row["code"], "type": sensor_type}
        if row["code"] != device.get("levelSensorCode"):
            zone = self.zones.sensor_owner(device["_id"], row["code"])
            if zone is None:
                raise ValueError(f"sensor '{row['code']}' is not bound to a zone")
            meta["zoneId"] = zone["_id"]
        return {"time": moment, "meta": meta, "value": value}


def _zone_for_export(zone: Document, serial_of: dict) -> dict:
    keys = (
        "name",
        "description",
        "soil",
        "areaM2",
        "rootDepthM",
        "moisture",
        "limits",
        "nominalFlowLpm",
        "valveChannel",
        "timezone",
        "active",
    )
    exported = {key: zone[key] for key in keys if zone.get(key) is not None}
    exported["sensors"] = [
        {key: sensor[key] for key in ("code", "type", "model") if sensor.get(key)}
        for sensor in zone.get("sensors", [])
    ]
    exported["deviceSerial"] = serial_of.get(zone.get("deviceId"))
    return exported


def _csv_line(values: list) -> str:
    buffer = io.StringIO()
    csv.writer(buffer, lineterminator="\n").writerow(values)
    return buffer.getvalue()


def _short(error: dict) -> str:
    location = ".".join(str(part) for part in error["loc"])
    return f"{location}: {error['msg']}"
