"""Report rows: plan versus fact and water consumption."""

from pydantic import BaseModel


class PlanFactRow(BaseModel):
    zoneId: str
    zone: str
    runs: int
    planLiters: float
    usedLiters: float
    diffLiters: float
    deviationPercent: float | None


class DailyWaterRow(BaseModel):
    day: str
    zoneId: str
    zone: str
    liters: float
    runs: int


class MoistureDailyRow(BaseModel):
    day: str
    zoneId: str
    avg: float
    min: float
    max: float
    count: int
