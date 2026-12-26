"""Detection of leaks, clogs and faulty sensors over the recent history.

The service gathers telemetry and finished runs of each active zone, calls the
pure detectors from :mod:`app.analytics.anomalies` and stores the findings in
``alerts``. The unique ``key`` keeps one alert per problem and run or day.
"""

from datetime import datetime, timedelta

from bson import ObjectId
from pymongo.database import Database

from app.analytics.anomalies import (
    Anomaly,
    Interval,
    detect_clog,
    detect_leak,
    detect_sensor_fault,
    detect_stuck_sensor,
)
from app.analytics.water_balance import moisture_gain_percent, plan_watering, water_need_liters
from app.core.i18n import translate
from app.core.security import utc_now
from app.models.enums import SensorType, WateringStatus
from app.repositories.base import Document
from app.repositories.entities import (
    AlertRepository,
    ReadingRepository,
    WateringRepository,
    ZoneRepository,
)
from app.schemas.analytics import AlertOut, AnalysisResult
from app.services.irrigation_service import SOAK_HOURS
from app.services.settings_service import SettingsService


class AnomalyService:
    def __init__(self, db: Database) -> None:
        self.zones = ZoneRepository(db)
        self.readings = ReadingRepository(db)
        self.waterings = WateringRepository(db)
        self.alerts = AlertRepository(db)
        self.settings = SettingsService(db).get()

    def analyze(self, hours: int, now: datetime | None = None) -> AnalysisResult:
        """Check every active zone for the last ``hours`` and store new alerts."""
        now = now or utc_now()
        since = now - timedelta(hours=hours)
        zones = self.zones.find({"active": True})
        found = new = 0
        for zone in zones:
            for anomaly, watering_id in self._zone_anomalies(zone, since, now):
                found += 1
                new += self._store(zone["_id"], anomaly, watering_id)
        return AnalysisResult(zones=len(zones), found=found, new=new)

    def find_all(
        self, zone_id: ObjectId | None, acknowledged: bool | None, locale: str, limit: int
    ) -> list[AlertOut]:
        query: Document = {}
        if zone_id is not None:
            query["zoneId"] = zone_id
        if acknowledged is not None:
            query["acknowledged"] = acknowledged
        found = self.alerts.find(query, sort=[("at", -1)], limit=limit)
        return [_alert_out(alert, locale) for alert in found]

    def acknowledge(self, alert_id: ObjectId, actor: Document, locale: str) -> AlertOut:
        changes = {"acknowledged": True, "acknowledgedBy": actor["username"]}
        return _alert_out(self.alerts.update(alert_id, changes), locale)

    def _zone_anomalies(
        self, zone: Document, since: datetime, now: datetime
    ) -> list[tuple[Anomaly, ObjectId | None]]:
        zone_id = zone["_id"]
        runs = self.waterings.finished_in_zone(zone_id, since - timedelta(hours=SOAK_HOURS))
        intervals = [Interval(run["startedAt"], run["finishedAt"]) for run in runs]
        running = self.waterings.find({"zoneId": zone_id, "status": WateringStatus.RUNNING})
        intervals += [Interval(run.get("startedAt", now), now) for run in running]
        flow = self.readings.series(zone_id, SensorType.FLOW, since, now)
        moisture = self.readings.series(zone_id, SensorType.MOISTURE, since, now)

        result: list[tuple[Anomaly, ObjectId | None]] = []
        leak = detect_leak(flow, intervals, self.settings.leakFlowLpm)
        if leak:
            result.append((leak, None))
        stuck = detect_stuck_sensor(moisture)
        if stuck:
            result.append((stuck, None))
        for run in runs:
            if run["startedAt"] < since:
                continue
            result += [(found, run["_id"]) for found in self._run_anomalies(zone, run, flow)]
        return result

    def _run_anomalies(
        self, zone: Document, run: Document, flow: list[tuple[datetime, float]]
    ) -> list[Anomaly]:
        interval = Interval(run["startedAt"], run["finishedAt"])
        used = run.get("usedLiters") or 0.0
        flow_in_run = [value for moment, value in flow if interval.contains(moment)]
        found = []
        clog = detect_clog(
            interval, used, zone["nominalFlowLpm"], self.settings.clogRatio, flow_in_run
        )
        if clog:
            found.append(clog)
        before, after = self._moisture_around(zone["_id"], interval)
        area, depth, limits = zone["areaM2"], zone["rootDepthM"], zone["limits"]
        need = water_need_liters(area, depth, zone["moisture"]["max"], before or 0.0)
        planned = plan_watering(
            need, zone["nominalFlowLpm"], limits["maxLiters"], limits["maxMinutes"]
        )
        fault = detect_sensor_fault(
            interval,
            used,
            planned.liters,
            before,
            after,
            self.settings.sensorFaultMinGainPercent,
            moisture_gain_percent(area, depth, used),
        )
        if fault:
            found.append(fault)
        return found

    def _moisture_around(
        self, zone_id: ObjectId, run: Interval
    ) -> tuple[float | None, float | None]:
        soak = timedelta(hours=SOAK_HOURS)
        before = self.readings.series(zone_id, SensorType.MOISTURE, run.start - soak, run.start)
        after = self.readings.series(zone_id, SensorType.MOISTURE, run.end, run.end + soak)
        return (
            before[-1][1] if before else None,
            max(value for _, value in after) if after else None,
        )

    def _store(self, zone_id: ObjectId, anomaly: Anomaly, watering_id: ObjectId | None) -> bool:
        scope = str(watering_id) if watering_id else f"{anomaly.at:%Y-%m-%d}"
        return self.alerts.upsert(
            {
                "key": f"{anomaly.code}:{zone_id}:{scope}",
                "zoneId": zone_id,
                "code": anomaly.code,
                "severity": anomaly.severity,
                "at": anomaly.at,
                "params": anomaly.params,
                "wateringId": watering_id,
                "acknowledged": False,
                "createdAt": utc_now(),
            }
        )


def _alert_out(alert: Document, locale: str) -> AlertOut:
    out = AlertOut.from_document(alert)
    out.message = translate(f"alert_{alert['code']}", locale, **alert.get("params", {}))
    return out
