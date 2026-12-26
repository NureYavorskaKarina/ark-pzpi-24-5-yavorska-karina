"""Deterministic rules that decide whether a watering command may run.

The function is pure: it receives every fact it needs and touches neither the
database nor the clock. This keeps the safety rules easy to test and to audit.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class RuleViolation:
    """Why a command was rejected: message code and its parameters."""

    code: str
    params: dict


@dataclass(frozen=True)
class CommandContext:
    """Facts about the zone and the equipment at the moment of the request."""

    zone_active: bool
    has_device: bool
    plan_liters: float
    plan_minutes: int
    max_liters: float
    max_minutes: int
    zone_busy: bool
    pump_busy: bool
    tank_level_percent: float | None
    level_age_minutes: float | None


@dataclass(frozen=True)
class SafetyThresholds:
    min_tank_level_percent: float
    level_max_age_minutes: int


def check_command(context: CommandContext, thresholds: SafetyThresholds) -> RuleViolation | None:
    """Return the first violated rule or ``None`` if the command is allowed.

    Rules are checked from the cheapest and most certain to the ones that
    depend on telemetry, so the stored reason is the most fundamental one.
    """
    if not context.zone_active:
        return RuleViolation("reject_zone_inactive", {})
    if not context.has_device:
        return RuleViolation("reject_no_device", {})
    if context.plan_liters > context.max_liters:
        return RuleViolation(
            "reject_volume_limit", {"value": context.plan_liters, "limit": context.max_liters}
        )
    if context.plan_minutes > context.max_minutes:
        return RuleViolation(
            "reject_duration_limit", {"value": context.plan_minutes, "limit": context.max_minutes}
        )
    if context.zone_busy:
        return RuleViolation("reject_zone_busy", {})
    if context.pump_busy:
        return RuleViolation("reject_pump_busy", {})
    return _check_water_level(context, thresholds)


def _check_water_level(
    context: CommandContext, thresholds: SafetyThresholds
) -> RuleViolation | None:
    """Running a pump without water damages it, so missing data also blocks."""
    if context.tank_level_percent is None or context.level_age_minutes is None:
        return RuleViolation("reject_no_level", {})
    if context.level_age_minutes > thresholds.level_max_age_minutes:
        return RuleViolation("reject_level_stale", {"age": round(context.level_age_minutes)})
    if context.tank_level_percent < thresholds.min_tank_level_percent:
        return RuleViolation(
            "reject_low_level",
            {"value": context.tank_level_percent, "limit": thresholds.min_tank_level_percent},
        )
    return None
