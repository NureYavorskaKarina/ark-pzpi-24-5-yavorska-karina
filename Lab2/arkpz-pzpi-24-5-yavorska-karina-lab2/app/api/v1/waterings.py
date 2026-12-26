"""Watering commands and their journal (user side)."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUser, DbDep, OperatorUser
from app.db.client import parse_object_id
from app.models.enums import WateringStatus, WateringType
from app.schemas.waterings import StopRequest, WateringCreate, WateringOut
from app.services.watering_service import WateringService

router = APIRouter(prefix="/waterings", tags=["waterings"])


@router.get("", response_model=list[WateringOut])
def list_waterings(
    _: CurrentUser,
    db: DbDep,
    zoneId: str | None = None,
    status_: Annotated[WateringStatus | None, Query(alias="status")] = None,
    type_: Annotated[WateringType | None, Query(alias="type")] = None,
    dateFrom: datetime | None = None,
    dateTo: datetime | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
    skip: Annotated[int, Query(ge=0)] = 0,
) -> list[WateringOut]:
    zone_id = parse_object_id(zoneId) if zoneId else None
    return WateringService(db).find_all(zone_id, status_, type_, dateFrom, dateTo, limit, skip)


@router.get("/{watering_id}", response_model=WateringOut)
def get_watering(watering_id: str, _: CurrentUser, db: DbDep) -> WateringOut:
    return WateringService(db).get(parse_object_id(watering_id))


@router.post("", status_code=status.HTTP_201_CREATED, response_model=WateringOut)
def create_watering(body: WateringCreate, user: OperatorUser, db: DbDep) -> WateringOut:
    """Manual launch. Rejected commands are also stored, with the reason."""
    return WateringService(db).create_manual(body, user)


@router.post("/{watering_id}/cancel", response_model=WateringOut)
def cancel_watering(watering_id: str, user: OperatorUser, db: DbDep) -> WateringOut:
    return WateringService(db).cancel(parse_object_id(watering_id), user)


@router.post("/{watering_id}/stop", response_model=WateringOut)
def stop_watering(
    watering_id: str, body: StopRequest, user: OperatorUser, db: DbDep
) -> WateringOut:
    """Request an emergency stop; the device confirms it on its next poll."""
    return WateringService(db).request_stop(parse_object_id(watering_id), body.reason, user)
