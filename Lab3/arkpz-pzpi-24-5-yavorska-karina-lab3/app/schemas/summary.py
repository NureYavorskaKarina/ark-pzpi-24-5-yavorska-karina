"""Zone summary in the units and the time zone of the reader."""

from pydantic import BaseModel

from app.models.enums import Units


class ZoneSummary(BaseModel):
    zone: str
    units: Units
    locale: str
    timezone: str
    localTime: str
    area: float
    areaUnit: str
    smoothedMoisture: float | None = None
    needVolume: float | None = None
    planVolume: float | None = None
    volumeUnit: str
    nominalFlow: float
    flowUnit: str
    lastWateringAt: str | None = None
    lastWateringVolume: float | None = None
