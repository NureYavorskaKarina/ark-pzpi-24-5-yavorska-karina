"""Linear trend of moisture and the forecast of the next watering.

Least squares fit ``y = a + b·t`` over the smoothed series. The slope ``b``
(% per hour) shows how fast the soil dries; with it the service estimates
when moisture reaches the lower bound of the target range.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Trend:
    slope_per_hour: float
    intercept: float
    r_squared: float


def linear_trend(hours: list[float], values: list[float]) -> Trend:
    """Ordinary least squares over pairs (hour, value)."""
    count = len(hours)
    if count != len(values) or count < 2:
        raise ValueError("at least two points of equal length are required")
    mean_t = sum(hours) / count
    mean_y = sum(values) / count
    s_tt = sum((t - mean_t) ** 2 for t in hours)
    if s_tt == 0:
        raise ValueError("time points must differ")
    s_ty = sum((t - mean_t) * (y - mean_y) for t, y in zip(hours, values, strict=True))
    slope = s_ty / s_tt
    intercept = mean_y - slope * mean_t
    s_yy = sum((y - mean_y) ** 2 for y in values)
    residual = sum((y - (intercept + slope * t)) ** 2 for t, y in zip(hours, values, strict=True))
    r_squared = 1 - residual / s_yy if s_yy > 0 else 1.0
    return Trend(slope, intercept, r_squared)


def hours_until(threshold: float, current: float, slope_per_hour: float) -> float | None:
    """Hours until a falling value reaches ``threshold``; ``None`` if it does not fall."""
    if current <= threshold:
        return 0.0
    if slope_per_hour >= 0:
        return None
    return (threshold - current) / slope_per_hour
