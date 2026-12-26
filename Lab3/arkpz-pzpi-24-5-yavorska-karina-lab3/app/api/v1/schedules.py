"""Watering schedules."""

from typing import Annotated

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUser, DbDep, OperatorUser
from app.db.client import parse_object_id
from app.schemas.schedules import ScheduleCreate, ScheduleOut, ScheduleUpdate
from app.services.schedule_service import ScheduleService

router = APIRouter(prefix="/schedules", tags=["schedules"])


@router.get("", response_model=list[ScheduleOut])
def list_schedules(
    _: CurrentUser,
    db: DbDep,
    zoneId: str | None = None,
    active: bool | None = None,
    day: Annotated[int | None, Query(ge=0, le=6)] = None,
) -> list[ScheduleOut]:
    zone_id = parse_object_id(zoneId) if zoneId else None
    return ScheduleService(db).find_all(zone_id, active, day)


@router.get("/{schedule_id}", response_model=ScheduleOut)
def get_schedule(schedule_id: str, _: CurrentUser, db: DbDep) -> ScheduleOut:
    return ScheduleService(db).get(parse_object_id(schedule_id))


@router.post("", status_code=status.HTTP_201_CREATED, response_model=ScheduleOut)
def create_schedule(body: ScheduleCreate, user: OperatorUser, db: DbDep) -> ScheduleOut:
    return ScheduleService(db).create(body, user)


@router.patch("/{schedule_id}", response_model=ScheduleOut)
def update_schedule(
    schedule_id: str, body: ScheduleUpdate, _: OperatorUser, db: DbDep
) -> ScheduleOut:
    return ScheduleService(db).update(parse_object_id(schedule_id), body)


@router.delete("/{schedule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_schedule(schedule_id: str, _: OperatorUser, db: DbDep) -> None:
    ScheduleService(db).delete(parse_object_id(schedule_id))
