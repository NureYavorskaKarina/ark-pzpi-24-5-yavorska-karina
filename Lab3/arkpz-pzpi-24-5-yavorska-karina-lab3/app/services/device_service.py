"""IoT devices: registry, token authentication, telemetry and command exchange.

A device authenticates with the header ``X-Device-Token``. The token is shown
once on registration; only its SHA-256 digest is stored.
"""

from datetime import timedelta

from bson import ObjectId
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.core.config import get_settings
from app.core.errors import AppError, AuthError, ConflictError, ForbiddenError
from app.core.security import new_token, token_digest, utc_now
from app.models.enums import DeviceStatus, SensorType, WateringType
from app.models.enums import WateringStatus as Status
from app.repositories.base import Document
from app.repositories.entities import (
    DeviceRepository,
    ReadingRepository,
    TelemetryPacketRepository,
    WateringRepository,
    ZoneRepository,
)
from app.schemas.devices import (
    CommandAck,
    DeviceCommand,
    DeviceCreate,
    DeviceOut,
    DevicePoll,
    DeviceUpdate,
    DeviceWithToken,
    LocalWateringReport,
    TelemetryPacket,
    TelemetryResult,
)
from app.schemas.waterings import WateringOut
from app.services.common import partial_changes
from app.services.watering_service import WateringService, ensure_owned_by, log_entry

DEVICE_ACTOR = "device"

# Which states a device report may move a command from, and where to.
ACK_TRANSITIONS: dict[str, tuple[list[Status], Status]] = {
    "started": ([Status.SENT], Status.RUNNING),
    "finished": ([Status.RUNNING], Status.DONE),
    "stopped": ([Status.SENT, Status.RUNNING], Status.STOPPED),
    "failed": ([Status.SENT, Status.RUNNING], Status.STOPPED),
}


class DeviceService:
    def __init__(self, db: Database) -> None:
        self.devices = DeviceRepository(db)
        self.zones = ZoneRepository(db)
        self.readings = ReadingRepository(db)
        self.packets = TelemetryPacketRepository(db)
        self.waterings = WateringRepository(db)
        self.watering_service = WateringService(db)

    # ---------------------------------------------------------------- registry

    def find_all(self) -> list[DeviceOut]:
        return [DeviceOut.from_document(d) for d in self.devices.find(sort=[("serial", 1)])]

    def get(self, device_id: ObjectId) -> DeviceOut:
        return DeviceOut.from_document(self.devices.get_or_raise(device_id))

    def register(self, data: DeviceCreate) -> DeviceWithToken:
        token = new_token()
        document = data.model_dump(exclude_none=True) | {
            "status": DeviceStatus.ACTIVE,
            "tokenHash": token_digest(token),
            "createdAt": utc_now(),
        }
        device = self.devices.insert(document)
        return DeviceWithToken(device=DeviceOut.from_document(device), deviceToken=token)

    def rotate_token(self, device_id: ObjectId) -> DeviceWithToken:
        """Issue a new token; the old one stops working immediately."""
        token = new_token()
        device = self.devices.update(device_id, {"tokenHash": token_digest(token)})
        return DeviceWithToken(device=DeviceOut.from_document(device), deviceToken=token)

    def update(self, device_id: ObjectId, data: DeviceUpdate) -> DeviceOut:
        return DeviceOut.from_document(self.devices.update(device_id, partial_changes(data)))

    def delete(self, device_id: ObjectId) -> None:
        if self.zones.exists({"deviceId": device_id}):
            raise ConflictError("device_has_zones")
        self.devices.delete(device_id)

    # ---------------------------------------------------------------- device side

    def authenticate(self, token: str | None) -> Document:
        """Resolve the device by its token or raise 401/403."""
        device = self.devices.by_token_digest(token_digest(token)) if token else None
        if device is None:
            raise AuthError("device_token_invalid")
        if device["status"] != DeviceStatus.ACTIVE:
            raise ForbiddenError("device_disabled")
        self.devices.touch(device["_id"], utc_now())
        return device

    def ingest(self, device: Document, packet: TelemetryPacket) -> TelemetryResult:
        """Store a batch of readings once, even if the device sends it again."""
        limit = get_settings().telemetry_batch_limit
        if len(packet.readings) > limit:
            raise AppError("batch_too_large", status_code=413, max=limit)
        documents = [self._reading_document(device, reading) for reading in packet.readings]
        try:
            self.packets.insert(
                {
                    "deviceId": device["_id"],
                    "packetId": packet.packetId,
                    "receivedAt": utc_now(),
                    "count": len(documents),
                }
            )
        except DuplicateKeyError:
            # The device did not receive our previous answer and resent the packet.
            return TelemetryResult(accepted=0, duplicate=True)
        if packet.firmware:
            self.devices.update(device["_id"], {"firmware": packet.firmware})
        return TelemetryResult(accepted=self.readings.insert_many(documents), duplicate=False)

    def poll(self, device: Document) -> DevicePoll:
        """Hand over the next pending command and the list of requested stops."""
        device_id = device["_id"]
        stop_ids = [
            str(w["_id"])
            for w in self.waterings.find(
                {
                    "deviceId": device_id,
                    "stopRequested": True,
                    "status": {"$in": [Status.SENT, Status.RUNNING]},
                }
            )
        ]
        start = None
        if not self.waterings.has_running_on_device(device_id):
            start = self._send_next(device_id)
        return DevicePoll(start=start, stop=stop_ids, serverTime=utc_now())

    def acknowledge(self, device: Document, watering_id: ObjectId, ack: CommandAck) -> WateringOut:
        """Apply the execution report of the device to the command."""
        watering = self.waterings.get_or_raise(watering_id)
        ensure_owned_by(watering, device["_id"])
        allowed_from, target = ACK_TRANSITIONS[ack.event]
        now = utc_now()
        changes: Document = {"startedAt": now} if target == Status.RUNNING else {"finishedAt": now}
        if ack.usedLiters is not None:
            changes["usedLiters"] = ack.usedLiters
        if ack.event == "failed":
            changes["reasonCode"] = "device_failed"
        entry = log_entry(ack.event, ack.note, DEVICE_ACTOR)
        return self.watering_service.move(watering_id, allowed_from, target, changes, entry)

    def record_local_run(self, device: Document, report: LocalWateringReport) -> WateringOut:
        """Journal a run that the device started without a server command."""
        zone = self.zones.sensor_owner(device["_id"], report.moistureCode)
        if zone is None:
            raise AppError("unknown_sensor", status_code=422, sensor=report.moistureCode)
        now = utc_now()
        started = report.startedAt or now - timedelta(seconds=report.durationS)
        finished = started + timedelta(seconds=report.durationS)
        status = Status.DONE if report.result == "finished" else Status.STOPPED
        document: Document = {
            "zoneId": zone["_id"],
            "deviceId": device["_id"],
            "scheduleId": None,
            "type": WateringType.LOCAL,
            "status": status,
            "createdBy": None,
            "createdAt": now,
            "planLiters": report.planLiters,
            "planMinutes": max(1, report.planMinutes),
            "usedLiters": report.usedLiters,
            "startedAt": started,
            "finishedAt": finished,
            "log": [
                {"at": started, "event": "started", "note": "local", "actor": DEVICE_ACTOR},
                log_entry(report.result, report.note, DEVICE_ACTOR) | {"at": finished},
            ],
        }
        if report.result == "failed":
            document["reasonCode"] = "device_failed"
            document["reason"] = report.note or "failed"
        return WateringOut.from_document(self.waterings.insert(document))

    def _send_next(self, device_id: ObjectId) -> DeviceCommand | None:
        pending = self.waterings.next_pending_for_device(device_id)
        if pending is None:
            return None
        sent = self.waterings.transition(
            pending["_id"],
            [Status.PENDING],
            {"status": Status.SENT, "sentAt": utc_now()},
            log_entry("sent", None, DEVICE_ACTOR),
        )
        if sent is None:  # cancelled between the query and the update
            return None
        zone = self.zones.get_or_raise(sent["zoneId"])
        return DeviceCommand(
            commandId=str(sent["_id"]),
            zoneId=str(zone["_id"]),
            valveChannel=zone["valveChannel"],
            planLiters=sent["planLiters"],
            planMinutes=sent["planMinutes"],
        )

    def _reading_document(self, device: Document, reading) -> Document:
        """Attach the reading to a zone by sensor code; tank level belongs to the device."""
        meta: Document = {"deviceId": device["_id"], "code": reading.code, "type": reading.type}
        is_tank_level = reading.type == SensorType.LEVEL and reading.code == device.get(
            "levelSensorCode"
        )
        if not is_tank_level:
            zone = self.zones.sensor_owner(device["_id"], reading.code)
            if zone is None:
                raise AppError("unknown_sensor", status_code=422, sensor=reading.code)
            meta["zoneId"] = zone["_id"]
        return {"time": reading.time or utc_now(), "meta": meta, "value": reading.value}
