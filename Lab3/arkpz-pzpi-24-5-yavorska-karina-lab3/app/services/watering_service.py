"""Watering commands: creation with safety rules, life cycle and journal.

State machine of a command::

    pending ──device poll──▶ sent ──ack started──▶ running ──ack finished──▶ done
       │                      │                       │
       └─cancel▶ cancelled    └──ack stopped/failed───┴──▶ stopped
    (rules failed) ▶ rejected

Every transition is a single atomic MongoDB update that also checks the
current status, and every transition appends an entry to the ``log`` array.
"""

from dataclasses import dataclass
from datetime import datetime

from bson import ObjectId
from pymongo.database import Database

from app.core.errors import AppError, ConflictError
from app.core.i18n import translate
from app.core.security import utc_now
from app.db.client import parse_object_id
from app.models.enums import SensorType, WateringType
from app.models.enums import WateringStatus as Status
from app.repositories.base import Document
from app.repositories.entities import ReadingRepository, WateringRepository, ZoneRepository
from app.schemas.waterings import WateringCreate, WateringOut
from app.services.settings_service import SettingsService
from app.services.watering_rules import (
    CommandContext,
    RuleViolation,
    SafetyThresholds,
    check_command,
)

# Journal texts are stored in Ukrainian, the primary language of the system.
JOURNAL_LOCALE = "uk"


@dataclass
class CommandRequest:
    """What should be watered, by whom and why (input of ``create_command``)."""

    watering_type: WateringType
    liters: float
    minutes: int
    actor: str
    author_id: ObjectId | None = None
    schedule_id: ObjectId | None = None
    slot: str | None = None
    note: str | None = None


def log_entry(event: str, note: str | None = None, actor: str | None = None) -> Document:
    """One record of the execution journal."""
    entry: Document = {"at": utc_now(), "event": event}
    if note:
        entry["note"] = note
    if actor:
        entry["actor"] = actor
    return entry


class WateringService:
    def __init__(self, db: Database) -> None:
        self.db = db
        self.waterings = WateringRepository(db)
        self.zones = ZoneRepository(db)
        self.readings = ReadingRepository(db)

    def find_all(
        self,
        zone_id: ObjectId | None,
        status: Status | None,
        watering_type: WateringType | None,
        date_from: datetime | None,
        date_to: datetime | None,
        limit: int,
        skip: int,
    ) -> list[WateringOut]:
        query: Document = {}
        if zone_id is not None:
            query["zoneId"] = zone_id
        if status is not None:
            query["status"] = status
        if watering_type is not None:
            query["type"] = watering_type
        period = {k: v for k, v in (("$gte", date_from), ("$lt", date_to)) if v is not None}
        if period:
            query["createdAt"] = period
        found = self.waterings.find(query, sort=[("createdAt", -1)], limit=limit, skip=skip)
        return [WateringOut.from_document(w) for w in found]

    def get(self, watering_id: ObjectId) -> WateringOut:
        return WateringOut.from_document(self.waterings.get_or_raise(watering_id))

    def create_manual(self, data: WateringCreate, author: Document) -> WateringOut:
        """Store the command as ``pending`` or, if a rule fails, as ``rejected``."""
        zone = self.zones.get_or_raise(parse_object_id(data.zoneId))
        request = CommandRequest(
            WateringType.MANUAL, data.planLiters, data.planMinutes, author["username"]
        )
        request.author_id, request.note = author["_id"], data.note
        return WateringOut.from_document(self.create_command(zone, request))

    def create_command(self, zone: Document, request: CommandRequest) -> Document:
        """Check the safety rules and insert the command with its first journal entry.

        Manual, automatic and scheduled commands share this path, so no source
        of commands can bypass the rules.
        """
        violation = self._evaluate(zone, request.liters, request.minutes)
        document: Document = {
            "zoneId": zone["_id"],
            "deviceId": zone.get("deviceId"),
            "scheduleId": request.schedule_id,
            "type": request.watering_type,
            "createdBy": request.author_id,
            "createdAt": utc_now(),
            "planLiters": request.liters,
            "planMinutes": request.minutes,
        }
        if request.slot:
            document["slot"] = request.slot
        if violation is None:
            document["status"] = Status.PENDING
            document["log"] = [log_entry("created", request.note, request.actor)]
        else:
            reason = translate(violation.code, JOURNAL_LOCALE, **violation.params)
            document |= {"status": Status.REJECTED, "reasonCode": violation.code, "reason": reason}
            document["log"] = [log_entry("rejected", reason, request.actor)]
        return self.waterings.insert(document)

    def record_skip(self, zone: Document, request: CommandRequest, code: str, **params) -> Document:
        """Store a run that the smart logic decided not to start (for the journal)."""
        reason = translate(code, JOURNAL_LOCALE, **params)
        document: Document = {
            "zoneId": zone["_id"],
            "deviceId": zone.get("deviceId"),
            "scheduleId": request.schedule_id,
            "type": request.watering_type,
            "createdBy": request.author_id,
            "createdAt": utc_now(),
            "planLiters": request.liters,
            "planMinutes": request.minutes,
            "status": Status.REJECTED,
            "reasonCode": code,
            "reason": reason,
            "log": [log_entry("skipped", reason, request.actor)],
        }
        if request.slot:
            document["slot"] = request.slot
        return self.waterings.insert(document)

    def cancel(self, watering_id: ObjectId, actor: Document) -> WateringOut:
        """A command can be cancelled only before the device has received it."""
        return self.move(
            watering_id,
            [Status.PENDING],
            Status.CANCELLED,
            {},
            log_entry("cancelled", None, actor["username"]),
        )

    def request_stop(self, watering_id: ObjectId, reason: str, actor: Document) -> WateringOut:
        """Ask the device to stop; the status changes when the device confirms."""
        current = self.waterings.get_or_raise(watering_id)
        allowed = [Status.SENT, Status.RUNNING]
        updated = self.waterings.transition(
            watering_id,
            allowed,
            {"stopRequested": True},
            log_entry("stop_requested", reason, actor["username"]),
        )
        if updated is None:
            raise ConflictError("invalid_transition", src=current["status"], dst="stop")
        return WateringOut.from_document(updated)

    def move(
        self,
        watering_id: ObjectId,
        allowed_from: list[Status],
        target: Status,
        changes: Document,
        entry: Document,
    ) -> WateringOut:
        """Change the status atomically or raise 409 if the current one does not allow it."""
        updated = self.waterings.transition(
            watering_id, allowed_from, changes | {"status": target}, entry
        )
        if updated is None:
            current = self.waterings.get_or_raise(watering_id)
            raise ConflictError("invalid_transition", src=current["status"], dst=target)
        return WateringOut.from_document(updated)

    def _evaluate(
        self, zone: Document, plan_liters: float, plan_minutes: int
    ) -> RuleViolation | None:
        """Collect facts for the safety rules and check them."""
        settings = SettingsService(self.db).get()
        device_id = zone.get("deviceId")
        level = self.readings.latest(device_id, SensorType.LEVEL) if device_id else None
        context = CommandContext(
            zone_active=zone["active"],
            has_device=device_id is not None,
            plan_liters=plan_liters,
            plan_minutes=plan_minutes,
            max_liters=zone["limits"]["maxLiters"],
            max_minutes=zone["limits"]["maxMinutes"],
            zone_busy=self.waterings.has_active_in_zone(zone["_id"]),
            pump_busy=bool(device_id) and self.waterings.has_running_on_device(device_id),
            tank_level_percent=level["value"] if level else None,
            level_age_minutes=_age_minutes(level["time"]) if level else None,
        )
        thresholds = SafetyThresholds(
            min_tank_level_percent=settings.minTankLevelPercent,
            level_max_age_minutes=settings.levelMaxAgeMinutes,
        )
        return check_command(context, thresholds)


def _age_minutes(moment: datetime) -> float:
    return (utc_now() - moment).total_seconds() / 60


def ensure_owned_by(watering: Document, device_id: ObjectId) -> None:
    """A device may only report on its own commands."""
    if watering.get("deviceId") != device_id:
        raise AppError("command_not_for_device", status_code=403)
