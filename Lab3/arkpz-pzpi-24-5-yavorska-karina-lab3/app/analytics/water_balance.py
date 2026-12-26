"""Water need of a zone from the soil moisture deficit in the root layer.

Formula (1) of Vision & Scope::

    V = A · d · (θt − θ) · 10

``A`` is the area in m², ``d`` the root depth in m, ``θt`` the target and ``θ``
the current volumetric moisture in %. One percent of a 1 m³ soil volume is
10 litres, hence the factor 10. The duration follows from ``t = V / Q``.
"""

import math
from dataclasses import dataclass

LITERS_PER_PERCENT_M3 = 10.0


@dataclass(frozen=True)
class WateringPlan:
    """Volume and duration of one run after the zone limits are applied."""

    need_liters: float
    liters: float
    minutes: int
    capped_by: str | None


def water_need_liters(
    area_m2: float, root_depth_m: float, target_percent: float, current_percent: float
) -> float:
    """Litres that raise the root layer moisture from current to target (never negative)."""
    if area_m2 <= 0 or root_depth_m <= 0:
        raise ValueError("area and root depth must be positive")
    deficit = max(0.0, target_percent - current_percent)
    return area_m2 * root_depth_m * deficit * LITERS_PER_PERCENT_M3


def moisture_gain_percent(area_m2: float, root_depth_m: float, liters: float) -> float:
    """Inverse of formula (1): expected moisture rise after ``liters`` of water."""
    return liters / (area_m2 * root_depth_m * LITERS_PER_PERCENT_M3)


def plan_watering(
    need_liters: float, nominal_flow_lpm: float, max_liters: float, max_minutes: int
) -> WateringPlan:
    """Limit the volume by the zone limits and derive the duration ``t = V / Q``.

    The duration is rounded up to whole minutes because the device counts
    minutes; if that exceeds the time limit, the volume is reduced to what the
    valve can deliver in ``max_minutes``.
    """
    if nominal_flow_lpm <= 0:
        raise ValueError("nominal flow must be positive")
    liters = need_liters
    capped_by = None
    if liters > max_liters:
        liters, capped_by = max_liters, "volume"
    minutes = math.ceil(liters / nominal_flow_lpm) if liters > 0 else 0
    if minutes > max_minutes:
        minutes, capped_by = max_minutes, "duration"
        liters = nominal_flow_lpm * max_minutes
    return WateringPlan(round(need_liters, 1), round(liters, 1), minutes, capped_by)
