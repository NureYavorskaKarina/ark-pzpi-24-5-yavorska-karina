"""Telemetry and reports: plan versus fact, daily water, daily moisture."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, DbDep
from app.db.client import parse_object_id
from app.models.enums import SensorType
from app.schemas.common import TimeRange
from app.schemas.devices import ReadingOut
from app.schemas.reports import DailyWaterRow, MoistureDailyRow, PlanFactRow
from app.services.report_service import ReportService

router = APIRouter(tags=["reports"])


def _optional_id(value: str | None):
    return parse_object_id(value) if value else None


@router.get("/readings", response_model=list[ReadingOut])
def list_readings(
    _: CurrentUser,
    db: DbDep,
    zoneId: str | None = None,
    deviceId: str | None = None,
    type_: Annotated[SensorType | None, Query(alias="type")] = None,
    dateFrom: datetime | None = None,
    dateTo: datetime | None = None,
    limit: Annotated[int, Query(ge=1, le=2000)] = 200,
) -> list[ReadingOut]:
    period = TimeRange(dateFrom=dateFrom, dateTo=dateTo)
    return ReportService(db).readings(
        _optional_id(zoneId), _optional_id(deviceId), type_, period, limit
    )


@router.get("/reports/plan-vs-fact", response_model=list[PlanFactRow])
def plan_vs_fact(
    _: CurrentUser,
    db: DbDep,
    zoneId: str | None = None,
    dateFrom: datetime | None = None,
    dateTo: datetime | None = None,
) -> list[PlanFactRow]:
    period = TimeRange(dateFrom=dateFrom, dateTo=dateTo)
    return ReportService(db).plan_vs_fact(period, _optional_id(zoneId))


@router.get("/reports/daily-water", response_model=list[DailyWaterRow])
def daily_water(
    _: CurrentUser,
    db: DbDep,
    zoneId: str | None = None,
    dateFrom: datetime | None = None,
    dateTo: datetime | None = None,
) -> list[DailyWaterRow]:
    period = TimeRange(dateFrom=dateFrom, dateTo=dateTo)
    return ReportService(db).daily_water(period, _optional_id(zoneId))


@router.get("/reports/moisture-daily", response_model=list[MoistureDailyRow])
def moisture_daily(
    _: CurrentUser,
    db: DbDep,
    zoneId: str | None = None,
    dateFrom: datetime | None = None,
    dateTo: datetime | None = None,
) -> list[MoistureDailyRow]:
    period = TimeRange(dateFrom=dateFrom, dateTo=dateTo)
    return ReportService(db).moisture_daily(period, _optional_id(zoneId))
