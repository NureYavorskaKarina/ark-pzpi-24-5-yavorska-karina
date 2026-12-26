"""Administration: business settings, scheduler, backups, data transfer,
certificates, audit journal and system state. Administrator only; every
changing action is written to the audit journal."""

import json
from datetime import date, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Body, Query, Request, status
from fastapi.responses import FileResponse, StreamingResponse

from app.api.deps import AdminUser, DbDep
from app.core.errors import AppError
from app.core.security import utc_now
from app.db.client import parse_object_id
from app.schemas.admin import (
    AuditOut,
    BackupInfo,
    CertificateInfo,
    CertificateRequest,
    CertificateUpload,
    CsvImportResult,
    ImportResult,
    RestoreResult,
    SystemInfo,
)
from app.schemas.analytics import SchedulerRun
from app.schemas.common import TimeRange
from app.schemas.settings import BusinessSettings, BusinessSettingsUpdate
from app.services.admin.audit_service import AuditService
from app.services.admin.backup_service import BackupService
from app.services.admin.certificate_service import CertificateService
from app.services.admin.system_service import SystemService
from app.services.admin.transfer_service import TransferService
from app.services.aggregation_service import AggregationService
from app.services.scheduler_service import SchedulerService
from app.services.settings_service import SettingsService

router = APIRouter(prefix="/admin", tags=["admin"])
MAX_UPLOAD_BYTES = 50 * 1024 * 1024


async def _read_body(request: Request) -> bytes:
    content = await request.body()
    if len(content) > MAX_UPLOAD_BYTES:
        raise AppError("upload_too_large", status_code=413, max=MAX_UPLOAD_BYTES // 1024 // 1024)
    return content


# ------------------------------------------------------------------ settings


@router.get("/settings", response_model=BusinessSettings)
def get_settings(_: AdminUser, db: DbDep) -> BusinessSettings:
    return SettingsService(db).get()


@router.patch("/settings", response_model=BusinessSettings)
def update_settings(body: BusinessSettingsUpdate, admin: AdminUser, db: DbDep) -> BusinessSettings:
    """Thresholds of the rules and analytics; applied to the next request."""
    result = SettingsService(db).update(body)
    AuditService(db).record(
        admin, "settings.update", "business", **body.model_dump(exclude_none=True)
    )
    return result


@router.post("/settings/reset", response_model=BusinessSettings)
def reset_settings(admin: AdminUser, db: DbDep) -> BusinessSettings:
    AuditService(db).record(admin, "settings.reset", "business")
    return SettingsService(db).reset()


# ------------------------------------------------------------------ scheduler and aggregates


@router.post("/scheduler/run", response_model=SchedulerRun)
def run_scheduler(admin: AdminUser, db: DbDep, at: datetime | None = None) -> SchedulerRun:
    """Run one scheduler tick now (or as if it were ``at``)."""
    result = SchedulerService(db).run_due(at or utc_now())
    AuditService(db).record(admin, "scheduler.run", "", created=result.created)
    return result


@router.post("/aggregates/rebuild")
def rebuild_aggregates(
    admin: AdminUser, db: DbDep, dateFrom: date | None = None, dateTo: date | None = None
) -> dict:
    last = dateTo or utc_now().date()
    first = dateFrom or last - timedelta(days=6)
    if first > last:
        raise AppError("invalid_period", status_code=422)
    rows = AggregationService(db).build_range(first, last)
    AuditService(db).record(admin, "aggregates.rebuild", f"{first}..{last}", rows=rows)
    return {"dateFrom": first, "dateTo": last, "rows": rows}


# ------------------------------------------------------------------ backups


@router.get("/backups", response_model=list[BackupInfo])
def list_backups(_: AdminUser, db: DbDep) -> list[BackupInfo]:
    return BackupService(db).find_all()


@router.post("/backups", status_code=status.HTTP_201_CREATED, response_model=BackupInfo)
def create_backup(admin: AdminUser, db: DbDep) -> BackupInfo:
    backup = BackupService(db).create()
    AuditService(db).record(admin, "backup.create", backup.name)
    return backup


@router.get("/backups/{name}", response_class=FileResponse)
def download_backup(name: str, _: AdminUser, db: DbDep) -> FileResponse:
    path = BackupService(db).path_of(name)
    return FileResponse(path, media_type="application/gzip", filename=name)


@router.post("/backups/upload", status_code=status.HTTP_201_CREATED, response_model=BackupInfo)
async def upload_backup(request: Request, admin: AdminUser, db: DbDep) -> BackupInfo:
    """Body: a backup file (application/gzip) downloaded earlier."""
    backup = BackupService(db).save_uploaded(await _read_body(request))
    AuditService(db).record(admin, "backup.upload", backup.name)
    return backup


@router.post("/backups/{name}/restore", response_model=RestoreResult)
def restore_backup(name: str, admin: AdminUser, db: DbDep) -> RestoreResult:
    """Replace all data with the backup; users must log in again."""
    result = BackupService(db).restore(name)
    AuditService(db).record(admin, "backup.restore", name)
    return result


@router.delete("/backups/{name}", status_code=status.HTTP_204_NO_CONTENT)
def delete_backup(name: str, admin: AdminUser, db: DbDep) -> None:
    BackupService(db).delete(name)
    AuditService(db).record(admin, "backup.delete", name)


# ------------------------------------------------------------------ export and import


@router.get("/export/config")
def export_config(admin: AdminUser, db: DbDep) -> StreamingResponse:
    """Settings, devices, zones and schedules as a JSON file."""
    content = json.dumps(TransferService(db).export_config(), ensure_ascii=False, indent=2)
    AuditService(db).record(admin, "config.export")
    filename = f"aquazone-config-{utc_now():%Y%m%d}.json"
    return StreamingResponse(
        iter([content]),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/import/config", response_model=ImportResult)
def import_config(body: Annotated[dict, Body()], admin: AdminUser, db: DbDep) -> ImportResult:
    result = TransferService(db).import_config(body, admin)
    AuditService(db).record(admin, "config.import", "", errors=len(result.errors))
    return result


@router.get("/export/readings.csv")
def export_readings(
    admin: AdminUser,
    db: DbDep,
    zoneId: str | None = None,
    dateFrom: datetime | None = None,
    dateTo: datetime | None = None,
) -> StreamingResponse:
    zone_id = parse_object_id(zoneId) if zoneId else None
    lines = TransferService(db).export_readings_csv(
        zone_id, TimeRange(dateFrom=dateFrom, dateTo=dateTo)
    )
    AuditService(db).record(admin, "readings.export", zoneId or "all")
    return StreamingResponse(
        lines,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="readings.csv"'},
    )


@router.post("/import/readings", response_model=CsvImportResult)
async def import_readings(request: Request, admin: AdminUser, db: DbDep) -> CsvImportResult:
    """Body: CSV text with the header ``time,deviceSerial,zone,code,type,value``."""
    text = (await _read_body(request)).decode("utf-8-sig")
    result = TransferService(db).import_readings_csv(text)
    AuditService(db).record(admin, "readings.import", "", accepted=result.accepted)
    return result


# ------------------------------------------------------------------ certificates


@router.get("/certificates", response_model=list[CertificateInfo])
def list_certificates(_: AdminUser) -> list[CertificateInfo]:
    return CertificateService().find_all()


@router.post(
    "/certificates/self-signed", status_code=status.HTTP_201_CREATED, response_model=CertificateInfo
)
def generate_certificate(body: CertificateRequest, admin: AdminUser, db: DbDep) -> CertificateInfo:
    info = CertificateService().generate_self_signed(body)
    AuditService(db).record(admin, "certificate.generate", info.name)
    return info


@router.post(
    "/certificates/upload", status_code=status.HTTP_201_CREATED, response_model=CertificateInfo
)
def upload_certificate(body: CertificateUpload, admin: AdminUser, db: DbDep) -> CertificateInfo:
    info = CertificateService().upload(body)
    AuditService(db).record(admin, "certificate.upload", info.name)
    return info


@router.post("/certificates/{name}/activate", response_model=CertificateInfo)
def activate_certificate(name: str, admin: AdminUser, db: DbDep) -> CertificateInfo:
    """Make the certificate the one served by the reverse proxy."""
    info = CertificateService().activate(name)
    AuditService(db).record(admin, "certificate.activate", name)
    return info


@router.delete("/certificates/{name}", status_code=status.HTTP_204_NO_CONTENT)
def delete_certificate(name: str, admin: AdminUser, db: DbDep) -> None:
    CertificateService().delete(name)
    AuditService(db).record(admin, "certificate.delete", name)


# ------------------------------------------------------------------ audit and system


@router.get("/audit", response_model=list[AuditOut])
def audit_journal(
    _: AdminUser,
    db: DbDep,
    actor: str | None = None,
    action: str | None = None,
    dateFrom: datetime | None = None,
    limit: Annotated[int, Query(ge=1, le=1000)] = 100,
) -> list[AuditOut]:
    return AuditService(db).find_all(actor, action, dateFrom, limit)


@router.get("/system", response_model=SystemInfo)
def system_info(_: AdminUser, db: DbDep) -> SystemInfo:
    return SystemService(db).info()
