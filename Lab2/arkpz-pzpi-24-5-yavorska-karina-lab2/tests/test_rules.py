"""Unit tests of the deterministic safety rules (no database)."""

from dataclasses import replace

import pytest

from app.services.watering_rules import CommandContext, SafetyThresholds, check_command

THRESHOLDS = SafetyThresholds(min_tank_level_percent=20, level_max_age_minutes=60)
ALLOWED = CommandContext(
    zone_active=True,
    has_device=True,
    plan_liters=100,
    plan_minutes=10,
    max_liters=400,
    max_minutes=40,
    zone_busy=False,
    pump_busy=False,
    tank_level_percent=80,
    level_age_minutes=5,
)


def test_allowed_command_passes() -> None:
    assert check_command(ALLOWED, THRESHOLDS) is None


def test_limits_are_inclusive() -> None:
    at_limits = replace(ALLOWED, plan_liters=400, plan_minutes=40)
    assert check_command(at_limits, THRESHOLDS) is None


@pytest.mark.parametrize(
    ("changes", "expected_code"),
    [
        ({"zone_active": False}, "reject_zone_inactive"),
        ({"has_device": False}, "reject_no_device"),
        ({"plan_liters": 400.5}, "reject_volume_limit"),
        ({"plan_minutes": 41}, "reject_duration_limit"),
        ({"zone_busy": True}, "reject_zone_busy"),
        ({"pump_busy": True}, "reject_pump_busy"),
        ({"tank_level_percent": None, "level_age_minutes": None}, "reject_no_level"),
        ({"level_age_minutes": 61}, "reject_level_stale"),
        ({"tank_level_percent": 19.9}, "reject_low_level"),
    ],
)
def test_each_rule_rejects(changes: dict, expected_code: str) -> None:
    violation = check_command(replace(ALLOWED, **changes), THRESHOLDS)
    assert violation is not None and violation.code == expected_code


def test_inactive_zone_reported_before_limits() -> None:
    context = replace(ALLOWED, zone_active=False, plan_liters=10_000)
    assert check_command(context, THRESHOLDS).code == "reject_zone_inactive"
