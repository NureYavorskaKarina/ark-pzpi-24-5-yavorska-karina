"""Smart irrigation: zone moisture state, recommendation and automatic watering.

Pipeline for one zone::

    readings ─▶ Hampel filter ─▶ EMA (2) ─▶ current moisture θ
                                         └▶ linear trend ─▶ hours to lower bound
    θ, target ─▶ water need V (1) ─▶ zone limits ─▶ V, t = V / Q
"""

from datetime import datetime, timedelta

from bson import ObjectId
from pymongo.database import Database

from app.analytics.quality import efficiency, plan_fact
from app.analytics.smoothing import smooth_series
from app.analytics.trend import hours_until, linear_trend
from app.analytics.water_balance import plan_watering, water_need_liters
from app.core.i18n import translate
from app.core.security import utc_now
from app.models.enums import SensorType, WateringType
from app.repositories.base import Document
from app.repositories.entities import ReadingRepository, WateringRepository, ZoneRepository
from app.schemas.analytics import AutoWateringResult, EfficiencyRow, Recommendation, ZoneState
from app.schemas.settings import BusinessSettings
from app.services.settings_service import SettingsService
from app.services.watering_service import CommandRequest, WateringService

# Water ahead of time if the soil reaches the lower bound within this horizon.
FORECAST_HORIZON_HOURS = 1.0
# How long after a run the moisture sensor needs to show the effect.
SOAK_HOURS = 2


class IrrigationService:
    def __init__(self, db: Database) -> None:
        self.db = db
        self.zones = ZoneRepository(db)
        self.readings = ReadingRepository(db)
        self.waterings = WateringRepository(db)
        self.settings: BusinessSettings = SettingsService(db).get()

    def zone_state(self, zone: Document, now: datetime | None = None) -> ZoneState:
        """Smoothed moisture, trend and the water need of the zone."""
        now = now or utc_now()
        since = now - timedelta(hours=self.settings.analysisHours)
        series = self.readings.series(zone["_id"], SensorType.MOISTURE, since, now)
        state = ZoneState(
            zoneId=str(zone["_id"]),
            zone=zone["name"],
            readings=len(series),
            targetMoisture=zone["moisture"]["max"],
            lowerMoisture=zone["moisture"]["min"],
        )
        if not series:
            return state
        values = [value for _, value in series]
        smoothed = smooth_series(values, self.settings.emaAlpha)
        current = smoothed[-1]
        state.rawMoisture = round(values[-1], 1)
        state.smoothedMoisture = round(current, 1)
        self._add_trend(state, self._drying_phase(zone, series, smoothed))
        need = water_need_liters(zone["areaM2"], zone["rootDepthM"], state.targetMoisture, current)
        limits = zone["limits"]
        plan = plan_watering(
            need, zone["nominalFlowLpm"], limits["maxLiters"], limits["maxMinutes"]
        )
        state.needLiters, state.planLiters = plan.need_liters, plan.liters
        state.planMinutes, state.cappedBy = plan.minutes, plan.capped_by
        return state

    def recommend(self, zone_id: ObjectId, locale: str = "uk") -> Recommendation:
        zone = self.zones.get_or_raise(zone_id)
        return self._recommend(zone, self.zone_state(zone), locale)

    def auto_water(
        self, zone_id: ObjectId, actor: Document, locale: str = "uk"
    ) -> AutoWateringResult:
        """Create an ``auto`` command when the recommendation says to water.

        The command goes through the same safety rules as a manual one.
        """
        zone = self.zones.get_or_raise(zone_id)
        recommendation = self._recommend(zone, self.zone_state(zone), locale)
        if recommendation.decision != "water":
            return AutoWateringResult(recommendation=recommendation)
        state = recommendation.state
        request = CommandRequest(
            WateringType.AUTO, state.planLiters, state.planMinutes, actor["username"]
        )
        request.author_id = actor["_id"]
        request.note = recommendation.reason
        command = WateringService(self.db).create_command(zone, request)
        return AutoWateringResult(
            recommendation=recommendation,
            wateringId=str(command["_id"]),
            status=command["status"],
        )

    def efficiency(self, zone_id: ObjectId, days: int) -> list[EfficiencyRow]:
        """Plan versus fact and moisture gain per 100 litres for finished runs."""
        zone = self.zones.get_or_raise(zone_id)
        since = utc_now() - timedelta(days=days)
        rows = []
        for run in self.waterings.finished_in_zone(zone["_id"], since):
            used = run.get("usedLiters") or 0.0
            check = plan_fact(run["planLiters"], used, self.settings.planTolerancePercent)
            gain = self.moisture_gain(zone["_id"], run)
            rows.append(
                EfficiencyRow(
                    wateringId=str(run["_id"]),
                    startedAt=run["startedAt"],
                    planLiters=run["planLiters"],
                    usedLiters=used,
                    deviationPercent=check.deviation_percent,
                    withinTolerance=check.within_tolerance,
                    moistureGain=None if gain is None else round(gain, 1),
                    gainPer100Liters=None if gain is None else efficiency(gain, used),
                )
            )
        return rows

    def moisture_gain(self, zone_id: ObjectId, run: Document) -> float | None:
        """Maximum moisture after the run minus the last value before it."""
        before = self.readings.series(
            zone_id,
            SensorType.MOISTURE,
            run["startedAt"] - timedelta(hours=SOAK_HOURS),
            run["startedAt"],
        )
        after = self.readings.series(
            zone_id,
            SensorType.MOISTURE,
            run["finishedAt"],
            run["finishedAt"] + timedelta(hours=SOAK_HOURS),
        )
        if not before or not after:
            return None
        return max(value for _, value in after) - before[-1][1]

    def _drying_phase(
        self, zone: Document, series: list[tuple[datetime, float]], smoothed: list[float]
    ) -> list[tuple[datetime, float]]:
        """Points after the end of the last run: only they show natural drying."""
        runs = self.waterings.finished_in_zone(zone["_id"], series[0][0])
        last_end = max((run["finishedAt"] for run in runs), default=None)
        pairs = [(moment, value) for (moment, _), value in zip(series, smoothed, strict=True)]
        if last_end is None:
            return pairs
        tail = [pair for pair in pairs if pair[0] > last_end]
        return tail if len(tail) >= 3 else pairs

    @staticmethod
    def _add_trend(state: ZoneState, points: list[tuple[datetime, float]]) -> None:
        if len(points) < 3:
            return
        origin = points[0][0]
        hours = [(moment - origin).total_seconds() / 3600 for moment, _ in points]
        try:
            trend = linear_trend(hours, [value for _, value in points])
        except ValueError:
            return
        state.trendPerHour = round(trend.slope_per_hour, 3)
        state.trendR2 = round(trend.r_squared, 2)
        left = hours_until(state.lowerMoisture, state.smoothedMoisture, trend.slope_per_hour)
        state.hoursToLowerBound = None if left is None else round(left, 1)

    @staticmethod
    def _recommend(zone: Document, state: ZoneState, locale: str) -> Recommendation:
        if state.smoothedMoisture is None:
            code, params, decision = "rec_no_data", {}, "no_data"
        elif state.smoothedMoisture < state.lowerMoisture:
            code, decision = "rec_dry", "water"
            params = {"value": state.smoothedMoisture, "limit": state.lowerMoisture}
        elif (
            state.hoursToLowerBound is not None
            and state.hoursToLowerBound <= FORECAST_HORIZON_HOURS
        ):
            code, decision = "rec_dry_soon", "water"
            params = {"hours": state.hoursToLowerBound}
        else:
            code, decision = "rec_moist_enough", "skip"
            params = {"value": state.smoothedMoisture, "limit": state.lowerMoisture}
        if decision == "water" and not state.planLiters:
            code, decision, params = (
                "rec_moist_enough",
                "skip",
                {"value": state.smoothedMoisture, "limit": state.lowerMoisture},
            )
        reason = translate(code, locale, **params)
        return Recommendation(decision=decision, reasonCode=code, reason=reason, state=state)
