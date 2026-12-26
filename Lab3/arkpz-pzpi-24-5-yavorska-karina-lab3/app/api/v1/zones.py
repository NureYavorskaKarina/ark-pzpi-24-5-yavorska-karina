"""Irrigation zones, sensors and binding to device channels."""

from typing import Annotated

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUser, DbDep, FieldUser, LocaleDep, OperatorUser
from app.db.client import parse_object_id
from app.models.enums import SoilType
from app.schemas.zones import DeviceBinding, SensorIn, ZoneCreate, ZoneOut, ZoneUpdate
from app.services.zone_service import ZoneService

router = APIRouter(prefix="/zones", tags=["zones"])


@router.get("", response_model=list[ZoneOut])
def list_zones(
    _: CurrentUser,
    db: DbDep,
    locale: LocaleDep,
    active: bool | None = None,
    soil: Annotated[list[SoilType] | None, Query()] = None,
    deviceId: str | None = None,
) -> list[ZoneOut]:
    device_id = parse_object_id(deviceId) if deviceId else None
    return ZoneService(db).find_all(active, soil, device_id, locale)


@router.get("/{zone_id}", response_model=ZoneOut)
def get_zone(zone_id: str, _: CurrentUser, db: DbDep) -> ZoneOut:
    return ZoneService(db).get(parse_object_id(zone_id))


@router.post("", status_code=status.HTTP_201_CREATED, response_model=ZoneOut)
def create_zone(body: ZoneCreate, _: OperatorUser, db: DbDep) -> ZoneOut:
    return ZoneService(db).create(body)


@router.patch("/{zone_id}", response_model=ZoneOut)
def update_zone(zone_id: str, body: ZoneUpdate, _: OperatorUser, db: DbDep) -> ZoneOut:
    return ZoneService(db).update(parse_object_id(zone_id), body)


@router.put("/{zone_id}/device", response_model=ZoneOut)
def bind_device(zone_id: str, body: DeviceBinding, _: OperatorUser, db: DbDep) -> ZoneOut:
    """Bind the zone valve to a channel of an IoT device (nulls unbind)."""
    return ZoneService(db).bind_device(parse_object_id(zone_id), body)


@router.delete("/{zone_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_zone(zone_id: str, _: OperatorUser, db: DbDep) -> None:
    ZoneService(db).delete(parse_object_id(zone_id))


@router.post("/{zone_id}/sensors", status_code=status.HTTP_201_CREATED, response_model=ZoneOut)
def add_sensor(zone_id: str, body: SensorIn, _: FieldUser, db: DbDep) -> ZoneOut:
    return ZoneService(db).add_sensor(parse_object_id(zone_id), body)


@router.delete("/{zone_id}/sensors/{code}", response_model=ZoneOut)
def remove_sensor(zone_id: str, code: str, _: FieldUser, db: DbDep) -> ZoneOut:
    return ZoneService(db).remove_sensor(parse_object_id(zone_id), code)
