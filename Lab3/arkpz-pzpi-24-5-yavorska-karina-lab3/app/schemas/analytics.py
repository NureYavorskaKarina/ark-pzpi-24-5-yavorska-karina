"""Results of the business logic: zone state, recommendations, alerts, drafts."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.models.enums import AlertCode, Severity
from app.schemas.common import DocumentModel

Decision = Literal["water", "skip", "no_data"]


class ZoneState(BaseModel):
    """Smoothed moisture, its trend and the computed water need of a zone."""

    zoneId: str
    zone: str
    readings: int
    rawMoisture: float | None = None
    smoothedMoisture: float | None = None
    targetMoisture: float
    lowerMoisture: float
    trendPerHour: float | None = None
    trendR2: float | None = None
    hoursToLowerBound: float | None = None
    needLiters: float | None = None
    planLiters: float | None = None
    planMinutes: int | None = None
    cappedBy: str | None = None


class Recommendation(BaseModel):
    decision: Decision
    reasonCode: str
    reason: str
    state: ZoneState


class AutoWateringResult(BaseModel):
    recommendation: Recommendation
    wateringId: str | None = None
    status: str | None = None


class SchedulerRun(BaseModel):
    at: datetime
    checked: int
    created: int
    skipped: int
    rejected: int
    duplicates: int


class AlertOut(DocumentModel):
    zoneId: str
    code: AlertCode
    severity: Severity
    at: datetime
    params: dict = Field(default_factory=dict)
    message: str = ""
    wateringId: str | None = None
    acknowledged: bool
    acknowledgedBy: str | None = None
    createdAt: datetime


class AnalysisResult(BaseModel):
    zones: int
    found: int
    new: int


class ZoneDailyOut(BaseModel):
    zoneId: str
    day: str
    moistureAvg: float | None = None
    moistureMin: float | None = None
    moistureMax: float | None = None
    readings: int
    liters: float
    planLiters: float
    runs: int


class EfficiencyRow(BaseModel):
    """Plan versus fact and moisture gain per 100 litres for one finished run."""

    wateringId: str
    startedAt: datetime
    planLiters: float
    usedLiters: float
    deviationPercent: float
    withinTolerance: bool
    moistureGain: float | None = None
    gainPer100Liters: float | None = None


class ScheduleDraftOut(BaseModel):
    days: list[int]
    startTime: str
    planLiters: float
    planMinutes: int
    dailyLossLiters: float
    coveragePercent: float


class AssistantAnswer(BaseModel):
    """Explanation in plain language and a draft schedule that is not stored."""

    source: Literal["llm", "rules"]
    explanation: str
    draft: ScheduleDraftOut | None = None
    alerts: int
