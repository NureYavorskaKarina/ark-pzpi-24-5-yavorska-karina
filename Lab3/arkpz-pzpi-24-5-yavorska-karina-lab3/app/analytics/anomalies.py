"""Rule based detection of equipment problems (feature MF-7).

* leak: flow above a threshold while no watering of the zone is running;
* clog: mean flow during a run below a share of the nominal flow;
* sensor fault: a run delivered enough water, but moisture did not rise
  (the expected rise follows from formula (1): ``Δθ = V / (A · d · 10)``);
* stuck sensor: the sensor returns practically the same value for hours.
"""

from dataclasses import dataclass, field
from datetime import datetime
from statistics import pstdev


@dataclass(frozen=True)
class Interval:
    start: datetime
    end: datetime

    def contains(self, moment: datetime) -> bool:
        return self.start <= moment <= self.end


@dataclass(frozen=True)
class Anomaly:
    code: str
    severity: str
    at: datetime
    params: dict = field(default_factory=dict)


def detect_leak(
    flow: list[tuple[datetime, float]], runs: list[Interval], threshold_lpm: float
) -> Anomaly | None:
    """The first flow reading above ``threshold_lpm`` outside all watering runs."""
    for moment, value in flow:
        if value > threshold_lpm and not any(run.contains(moment) for run in runs):
            return Anomaly("leak", "critical", moment, {"flow": round(value, 2)})
    return None


def detect_clog(
    run: Interval,
    used_liters: float,
    nominal_flow_lpm: float,
    ratio: float,
    flow_during_run: list[float] | None = None,
) -> Anomaly | None:
    """Mean flow of the run is lower than ``ratio`` of the nominal flow.

    Flow readings are used when the device sent them; otherwise the mean flow
    is the volume divided by the run duration.
    """
    if flow_during_run:
        mean_flow = sum(flow_during_run) / len(flow_during_run)
    else:
        minutes = (run.end - run.start).total_seconds() / 60
        if minutes <= 0:
            return None
        mean_flow = used_liters / minutes
    if mean_flow < ratio * nominal_flow_lpm:
        params = {"flow": round(mean_flow, 2), "nominal": nominal_flow_lpm}
        return Anomaly("clog", "warning", run.end, params)
    return None


def detect_sensor_fault(
    run: Interval,
    used_liters: float,
    planned_liters: float,
    moisture_before: float | None,
    moisture_after: float | None,
    min_gain_percent: float,
    expected_gain_percent: float,
) -> Anomaly | None:
    """Over half of the computed volume was delivered, but moisture hardly rose.

    The required rise is ``min_gain_percent`` (2 % by default), but never more
    than half of the rise the delivered water should give by formula (1):
    a small run on a big zone cannot be expected to add 2 %.
    """
    if moisture_before is None or moisture_after is None or planned_liters <= 0:
        return None
    gain = moisture_after - moisture_before
    threshold = min(min_gain_percent, 0.5 * expected_gain_percent)
    if used_liters >= 0.5 * planned_liters and gain < threshold:
        params = {"gain": round(gain, 1), "liters": round(used_liters, 1)}
        return Anomaly("sensor_fault", "warning", run.end, params)
    return None


def detect_stuck_sensor(
    series: list[tuple[datetime, float]], min_points: int = 12, min_std: float = 0.05
) -> Anomaly | None:
    """A long series with almost zero spread means the sensor is frozen."""
    if len(series) < min_points:
        return None
    values = [value for _, value in series]
    if pstdev(values) < min_std:
        return Anomaly("stuck_sensor", "warning", series[-1][0], {"value": values[-1]})
    return None
