"""Runtime parameters of the business logic, editable by an administrator."""

from pydantic import BaseModel, Field

from app.schemas.common import ApiModel


class BusinessSettings(BaseModel):
    """Thresholds of the safety rules, analytics and the scheduler."""

    minTankLevelPercent: float = Field(20.0, ge=0, le=100)
    levelMaxAgeMinutes: int = Field(60, ge=1, le=24 * 60)
    emaAlpha: float = Field(0.3, ge=0.1, le=0.5, description="EMA smoothing factor")
    analysisHours: int = Field(24, ge=3, le=24 * 7, description="History used by analytics")
    planTolerancePercent: float = Field(10.0, ge=1, le=50)
    leakFlowLpm: float = Field(0.5, ge=0, description="Flow outside runs that means a leak")
    clogRatio: float = Field(0.5, gt=0, le=1, description="Share of nominal flow")
    sensorFaultMinGainPercent: float = Field(2.0, ge=0, le=20)
    smartSchedules: bool = Field(True, description="Skip or shorten runs by soil moisture")
    schedulerEnabled: bool = True


class BusinessSettingsUpdate(ApiModel):
    minTankLevelPercent: float | None = Field(None, ge=0, le=100)
    levelMaxAgeMinutes: int | None = Field(None, ge=1, le=24 * 60)
    emaAlpha: float | None = Field(None, ge=0.1, le=0.5)
    analysisHours: int | None = Field(None, ge=3, le=24 * 7)
    planTolerancePercent: float | None = Field(None, ge=1, le=50)
    leakFlowLpm: float | None = Field(None, ge=0)
    clogRatio: float | None = Field(None, gt=0, le=1)
    sensorFaultMinGainPercent: float | None = Field(None, ge=0, le=20)
    smartSchedules: bool | None = None
    schedulerEnabled: bool | None = None
