"""Quality indicators of finished waterings."""

from dataclasses import dataclass


@dataclass(frozen=True)
class PlanFact:
    deviation_percent: float
    within_tolerance: bool


def plan_fact(plan_liters: float, used_liters: float, tolerance_percent: float) -> PlanFact:
    """δ = (Vf − Vp) / Vp · 100 %; the run follows the plan when |δ| ≤ tolerance."""
    if plan_liters <= 0:
        raise ValueError("planned volume must be positive")
    deviation = (used_liters - plan_liters) / plan_liters * 100
    return PlanFact(round(deviation, 1), abs(deviation) <= tolerance_percent)


def efficiency(moisture_gain_percent: float, used_liters: float) -> float | None:
    """Moisture gain per 100 litres; comparable between zones of any size."""
    if used_liters <= 0:
        return None
    return round(moisture_gain_percent / used_liters * 100, 3)
