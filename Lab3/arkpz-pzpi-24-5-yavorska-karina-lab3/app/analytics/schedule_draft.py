"""Draft of a watering schedule from the observed drying rate.

Daily water loss ``L = A · d · r · 24 · 10`` litres, where ``r`` is the drying
rate in % per hour (minus the trend slope). The weekly loss ``7 · L`` is split
into the fewest runs that fit the zone limits: ``n = ceil(7 · L / Vmax)``,
where ``Vmax`` is the smaller of the volume limit and ``Q · tmax``. One run
then delivers ``7 · L / n`` litres. When even daily runs at the limit cannot
replace the loss, ``coveragePercent`` shows which share of it they cover.
"""

import math
from dataclasses import dataclass

from app.analytics.water_balance import LITERS_PER_PERCENT_M3, plan_watering

# Spread n runs over the week: index = runs per week, value = week days (0 = Sunday).
WEEK_PATTERNS = {
    1: [3],
    2: [1, 4],
    3: [1, 3, 5],
    4: [0, 2, 4, 6],
    5: [1, 2, 3, 4, 5],
    6: [1, 2, 3, 4, 5, 6],
    7: [0, 1, 2, 3, 4, 5, 6],
}
MORNING_START = "06:00"


@dataclass(frozen=True)
class ScheduleDraft:
    days: list[int]
    startTime: str
    planLiters: float
    planMinutes: int
    dailyLossLiters: float
    coveragePercent: float


def daily_loss_liters(area_m2: float, root_depth_m: float, slope_per_hour: float) -> float:
    """Water the zone loses per day if it keeps drying at the current rate."""
    drying_rate = max(0.0, -slope_per_hour)
    return area_m2 * root_depth_m * drying_rate * 24 * LITERS_PER_PERCENT_M3


def draft_schedule(
    daily_loss: float, nominal_flow_lpm: float, max_liters: float, max_minutes: int
) -> ScheduleDraft | None:
    """Fewest runs per week that replace the weekly loss within the limits."""
    if daily_loss <= 0:
        return None
    per_run_capacity = min(max_liters, nominal_flow_lpm * max_minutes)
    weekly = 7 * daily_loss
    runs = min(7, max(1, math.ceil(weekly / per_run_capacity)))
    plan = plan_watering(weekly / runs, nominal_flow_lpm, max_liters, max_minutes)
    coverage = min(100.0, runs * plan.liters / weekly * 100)
    return ScheduleDraft(
        days=WEEK_PATTERNS[runs],
        startTime=MORNING_START,
        planLiters=plan.liters,
        planMinutes=max(1, plan.minutes),
        dailyLossLiters=round(daily_loss, 1),
        coveragePercent=round(coverage, 1),
    )
