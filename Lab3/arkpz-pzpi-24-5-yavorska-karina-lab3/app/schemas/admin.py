"""Administration: backups, import results, certificates, audit, system state."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import ApiModel, DocumentModel


class BackupInfo(BaseModel):
    name: str
    createdAt: datetime
    sizeBytes: int
    collections: dict[str, int]


class RestoreResult(BaseModel):
    name: str
    collections: dict[str, int]


class ImportResult(BaseModel):
    zonesCreated: int = 0
    zonesUpdated: int = 0
    schedulesCreated: int = 0
    schedulesUpdated: int = 0
    settingsApplied: bool = False
    errors: list[str] = Field(default_factory=list)


class CsvImportResult(BaseModel):
    accepted: int
    skipped: int
    errors: list[str] = Field(default_factory=list)


class CertificateRequest(ApiModel):
    commonName: str = Field(min_length=1, max_length=64, examples=["aquazone.local"])
    altNames: list[str] = Field(default_factory=list, max_length=10)
    days: int = Field(365, ge=1, le=825)


class CertificateUpload(ApiModel):
    certificatePem: str = Field(min_length=50)
    privateKeyPem: str = Field(min_length=50)


class CertificateInfo(BaseModel):
    name: str
    subject: str
    issuer: str
    altNames: list[str]
    notBefore: datetime
    notAfter: datetime
    daysLeft: int
    selfSigned: bool
    sha256: str
    active: bool
    status: Literal["valid", "expiring", "expired"]


class AuditOut(DocumentModel):
    at: datetime
    actor: str
    action: str
    target: str = ""
    details: dict = Field(default_factory=dict)


class CollectionStat(BaseModel):
    name: str
    documents: int


class SystemInfo(BaseModel):
    version: str
    serverTime: datetime
    mongoVersion: str
    dataSizeBytes: int
    storageSizeBytes: int
    collections: list[CollectionStat]
    schedulerEnabled: bool
    llmConfigured: bool


class GdprDeleteRequest(ApiModel):
    password: str = Field(max_length=100)
