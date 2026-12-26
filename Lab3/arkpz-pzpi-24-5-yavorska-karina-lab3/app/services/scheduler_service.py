"""Scheduler: turns schedules into watering commands at the zone local time.

Schedules keep ``days`` and ``startTime`` in the time zone of the zone, the
server works in UTC. Every tick converts *now* to the zone time zone and
creates a command for each schedule whose start falls into the tick window.
The unique index ``(scheduleId, slot)`` makes a second tick harmless.

With smart schedules on, the planned volume is reduced to the computed need
and the run is skipped when the soil is already moist enough.
"""

import logging
import math
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.core.security import utc_now
from app.models.enums import WateringStatus, WateringType
from app.repositories.base import Document
from app.repositories.entities import ScheduleRepository, ZoneRepository
from app.schemas.analytics import SchedulerRun
from app.services.irrigation_service import IrrigationService
from app.services.settings_service import SettingsService
from app.services.watering_service import CommandRequest, WateringService

logger = logging.getLogger(__name__)
SCHEDULER_ACTOR = "scheduler"


def local_slot(
    now: datetime, timezone: str, days: list[int], start: str, window: timedelta
) -> str | None:
    """Slot key ``YYYY-MM-DDTHH:MM`` if the schedule starts within ``[start, start + window)``.

    ``days`` use 0 = Sunday … 6 = Saturday, Python uses 0 = Monday, hence the shift.
    """
    try:
        local = now.astimezone(ZoneInfo(timezone))
    except ZoneInfoNotFoundError:
        logger.warning("Unknown time zone %s, using UTC", timezone)
        local = now
    hour, minute = (int(part) for part in start.split(":"))
    begin = local.replace(hour=hour, minute=minute, second=0, microsecond=0)
    weekday = (begin.weekday() + 1) % 7
    if weekday in days and begin <= local < begin + window:
        return f"{begin:%Y-%m-%d}T{start}"
    return None


class SchedulerService:
    def __init__(self, db: Database) -> None:
        self.db = db
        self.schedules = ScheduleRepository(db)
        self.zones = ZoneRepository(db)
        self.settings = SettingsService(db).get()

    def run_due(self, now: datetime | None = None, window_seconds: int = 120) -> SchedulerRun:
        """Create commands for every schedule due at ``now``."""
        now = now or utc_now()
        result = SchedulerRun(at=now, checked=0, created=0, skipped=0, rejected=0, duplicates=0)
        window = timedelta(seconds=window_seconds)
        for schedule in self.schedules.find({"active": True}):
            result.checked += 1
            zone = self.zones.get(schedule["zoneId"])
            if zone is None or not zone["active"]:
                continue
            slot = local_slot(
                now, zone["timezone"], schedule["days"], schedule["startTime"], window
            )
            if slot is None:
                continue
            try:
                outcome = self._launch(zone, schedule, slot, now)
            except DuplicateKeyError:
                result.duplicates += 1
                continue
            if outcome == "skipped":
                result.skipped += 1
            elif outcome == WateringStatus.REJECTED:
                result.rejected += 1
            else:
                result.created += 1
        return result

    def _launch(self, zone: Document, schedule: Document, slot: str, now: datetime) -> str:
        request = CommandRequest(
            WateringType.SCHEDULED, schedule["planLiters"], schedule["planMinutes"], SCHEDULER_ACTOR
        )
        request.schedule_id, request.slot = schedule["_id"], slot
        request.author_id = schedule.get("createdBy")
        watering = WateringService(self.db)
        if self.settings.smartSchedules:
            state = IrrigationService(self.db).zone_state(zone, now)
            if state.needLiters is not None:
                if state.planLiters <= 0:
                    watering.record_skip(
                        zone,
                        request,
                        "skip_soil_moist",
                        value=state.smoothedMoisture,
                        limit=state.targetMoisture,
                    )
                    return "skipped"
                request.liters = min(schedule["planLiters"], state.planLiters)
                needed_minutes = math.ceil(request.liters / zone["nominalFlowLpm"])
                request.minutes = max(1, min(schedule["planMinutes"], needed_minutes))
                request.note = f"smart: {state.smoothedMoisture} % → {state.targetMoisture} %"
        return watering.create_command(zone, request)["status"]
