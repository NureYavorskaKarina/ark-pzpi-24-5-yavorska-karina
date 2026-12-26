"""Business logic endpoints: zone state, recommendations, automatic watering,
efficiency, alerts, daily aggregates and the assistant."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, DbDep, FieldUser, LocaleDep, OperatorUser
from app.core import units as convert
from app.core.localization import format_local
from app.core.security import utc_now
from app.db.client import parse_object_id
from app.models.enums import FINISHED_WATERING_STATUSES, Units
from app.repositories.entities import WateringRepository, ZoneRepository
from app.schemas.analytics import (
    AlertOut,
    AnalysisResult,
    AssistantAnswer,
    AutoWateringResult,
    EfficiencyRow,
    Recommendation,
    ZoneDailyOut,
    ZoneState,
)
from app.schemas.summary import ZoneSummary
from app.services.aggregation_service import AggregationService
from app.services.anomaly_service import AnomalyService
from app.services.assistant_service import AssistantService
from app.services.irrigation_service import IrrigationService

router = APIRouter(tags=["analytics"])


@router.get("/zones/{zone_id}/state", response_model=ZoneState)
def zone_state(zone_id: str, _: CurrentUser, db: DbDep) -> ZoneState:
    """Smoothed moisture (Hampel + EMA), trend and water need by formula (1)."""
    zone = ZoneRepository(db).get_or_raise(parse_object_id(zone_id))
    return IrrigationService(db).zone_state(zone)


@router.get("/zones/{zone_id}/recommendation", response_model=Recommendation)
def recommendation(zone_id: str, _: CurrentUser, db: DbDep, locale: LocaleDep) -> Recommendation:
    return IrrigationService(db).recommend(parse_object_id(zone_id), locale)


@router.post("/zones/{zone_id}/auto-watering", response_model=AutoWateringResult)
def auto_watering(
    zone_id: str, operator: OperatorUser, db: DbDep, locale: LocaleDep
) -> AutoWateringResult:
    """Create a command with the computed volume if the zone needs water."""
    return IrrigationService(db).auto_water(parse_object_id(zone_id), operator, locale)


@router.get("/zones/{zone_id}/efficiency", response_model=list[EfficiencyRow])
def efficiency(
    zone_id: str,
    _: CurrentUser,
    db: DbDep,
    days: Annotated[int, Query(ge=1, le=90)] = 7,
) -> list[EfficiencyRow]:
    """Plan versus fact deviation and moisture gain per 100 litres for each run."""
    return IrrigationService(db).efficiency(parse_object_id(zone_id), days)


@router.get("/zones/{zone_id}/summary", response_model=ZoneSummary)
def zone_summary(
    zone_id: str,
    user: CurrentUser,
    db: DbDep,
    locale: LocaleDep,
    units: Units | None = None,
) -> ZoneSummary:
    """Zone figures in the units of the user and times in the zone time zone."""
    chosen = units or Units(user["units"])
    zone = ZoneRepository(db).get_or_raise(parse_object_id(zone_id))
    state = IrrigationService(db).zone_state(zone)
    last = WateringRepository(db).find(
        {"zoneId": zone["_id"], "status": {"$in": list(FINISHED_WATERING_STATUSES)}},
        sort=[("startedAt", -1)],
        limit=1,
    )
    last_run = last[0] if last else {}
    return ZoneSummary(
        zone=zone["name"],
        units=chosen,
        locale=locale,
        timezone=zone["timezone"],
        localTime=format_local(utc_now(), zone["timezone"], locale),
        area=convert.area(zone["areaM2"], chosen),
        areaUnit=convert.AREA_UNIT[chosen],
        smoothedMoisture=state.smoothedMoisture,
        needVolume=convert.volume(state.needLiters, chosen),
        planVolume=convert.volume(state.planLiters, chosen),
        volumeUnit=convert.VOLUME_UNIT[chosen],
        nominalFlow=convert.volume(zone["nominalFlowLpm"], chosen),
        flowUnit=convert.FLOW_UNIT[chosen],
        lastWateringAt=format_local(last_run.get("startedAt"), zone["timezone"], locale),
        lastWateringVolume=convert.volume(last_run.get("usedLiters"), chosen),
    )


@router.post("/zones/{zone_id}/assistant", response_model=AssistantAnswer)
def assistant(zone_id: str, _: OperatorUser, db: DbDep, locale: LocaleDep) -> AssistantAnswer:
    """Explanation of the zone state and a draft schedule (not saved)."""
    return AssistantService(db).advise(parse_object_id(zone_id), locale)


@router.get("/alerts", response_model=list[AlertOut])
def list_alerts(
    _: CurrentUser,
    db: DbDep,
    locale: LocaleDep,
    zoneId: str | None = None,
    acknowledged: bool | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[AlertOut]:
    zone_id = parse_object_id(zoneId) if zoneId else None
    return AnomalyService(db).find_all(zone_id, acknowledged, locale, limit)


@router.post("/alerts/analyze", response_model=AnalysisResult)
def analyze(
    _: OperatorUser, db: DbDep, hours: Annotated[int, Query(ge=1, le=24 * 30)] = 24
) -> AnalysisResult:
    """Search for leaks, clogs and faulty sensors in the last ``hours``."""
    return AnomalyService(db).analyze(hours)


@router.post("/alerts/{alert_id}/ack", response_model=AlertOut)
def acknowledge(alert_id: str, user: FieldUser, db: DbDep, locale: LocaleDep) -> AlertOut:
    return AnomalyService(db).acknowledge(parse_object_id(alert_id), user, locale)


@router.get("/reports/zone-daily", response_model=list[ZoneDailyOut])
def zone_daily(
    _: CurrentUser,
    db: DbDep,
    zoneId: str | None = None,
    dateFrom: date | None = None,
    dateTo: date | None = None,
) -> list[ZoneDailyOut]:
    """Materialized daily aggregates (built by the scheduler or an administrator)."""
    zone_id = parse_object_id(zoneId) if zoneId else None
    return AggregationService(db).find(zone_id, dateFrom, dateTo)
