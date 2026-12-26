"""Device registry (users) and the endpoints called by the IoT client itself."""

from fastapi import APIRouter, status

from app.api.deps import AdminUser, CurrentDevice, DbDep, FieldUser
from app.db.client import parse_object_id
from app.schemas.devices import (
    CommandAck,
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
from app.services.device_service import DeviceService

router = APIRouter(prefix="/devices", tags=["devices"])
device_router = APIRouter(prefix="/device", tags=["device"])


@router.get("", response_model=list[DeviceOut])
def list_devices(_: FieldUser, db: DbDep) -> list[DeviceOut]:
    return DeviceService(db).find_all()


@router.get("/{device_id}", response_model=DeviceOut)
def get_device(device_id: str, _: FieldUser, db: DbDep) -> DeviceOut:
    return DeviceService(db).get(parse_object_id(device_id))


@router.post("", status_code=status.HTTP_201_CREATED, response_model=DeviceWithToken)
def register_device(body: DeviceCreate, _: AdminUser, db: DbDep) -> DeviceWithToken:
    """Register an ESP32 node. The token is shown only in this response."""
    return DeviceService(db).register(body)


@router.post("/{device_id}/token", response_model=DeviceWithToken)
def rotate_device_token(device_id: str, _: AdminUser, db: DbDep) -> DeviceWithToken:
    return DeviceService(db).rotate_token(parse_object_id(device_id))


@router.patch("/{device_id}", response_model=DeviceOut)
def update_device(device_id: str, body: DeviceUpdate, _: AdminUser, db: DbDep) -> DeviceOut:
    return DeviceService(db).update(parse_object_id(device_id), body)


@router.delete("/{device_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_device(device_id: str, _: AdminUser, db: DbDep) -> None:
    DeviceService(db).delete(parse_object_id(device_id))


@device_router.post("/telemetry", response_model=TelemetryResult)
def send_telemetry(packet: TelemetryPacket, device: CurrentDevice, db: DbDep) -> TelemetryResult:
    """Batch of readings from the device; a repeated ``packetId`` is ignored."""
    return DeviceService(db).ingest(device, packet)


@device_router.get("/commands", response_model=DevicePoll)
def poll_commands(device: CurrentDevice, db: DbDep) -> DevicePoll:
    """Next command to start and the commands the user asked to stop."""
    return DeviceService(db).poll(device)


@device_router.post("/local-waterings", status_code=201, response_model=WateringOut)
def report_local_watering(
    body: LocalWateringReport, device: CurrentDevice, db: DbDep
) -> WateringOut:
    """Journal a run the device performed on its own while it was offline."""
    return DeviceService(db).record_local_run(device, body)


@device_router.post("/commands/{watering_id}/ack", response_model=WateringOut)
def acknowledge_command(
    watering_id: str, body: CommandAck, device: CurrentDevice, db: DbDep
) -> WateringOut:
    """Report that a command started, finished, was stopped or failed."""
    return DeviceService(db).acknowledge(device, parse_object_id(watering_id), body)
