"""Mathematical methods of the business logic (no database)."""

from datetime import UTC, datetime, timedelta

import pytest

from app.analytics.anomalies import (
    Interval,
    detect_clog,
    detect_leak,
    detect_sensor_fault,
    detect_stuck_sensor,
)
from app.analytics.quality import efficiency, plan_fact
from app.analytics.schedule_draft import daily_loss_liters, draft_schedule
from app.analytics.smoothing import ema, hampel_filter, smooth_series
from app.analytics.trend import hours_until, linear_trend
from app.analytics.water_balance import moisture_gain_percent, plan_watering, water_need_liters
from app.core import units
from app.models.enums import Units

T0 = datetime(2026, 6, 1, 6, 0, tzinfo=UTC)


def test_water_need_by_formula_one():
    # 100 m² · 0.3 m · (60 − 45) % · 10 = 4500 L
    assert water_need_liters(100, 0.3, 60, 45) == pytest.approx(4500)
    assert water_need_liters(100, 0.3, 60, 70) == 0
    assert moisture_gain_percent(100, 0.3, 4500) == pytest.approx(15)


def test_water_need_rejects_bad_geometry():
    with pytest.raises(ValueError):
        water_need_liters(0, 0.3, 60, 40)


def test_plan_is_capped_by_volume_and_duration():
    by_volume = plan_watering(4500, nominal_flow_lpm=200, max_liters=400, max_minutes=40)
    assert (by_volume.liters, by_volume.minutes, by_volume.capped_by) == (400, 2, "volume")
    by_time = plan_watering(300, nominal_flow_lpm=10, max_liters=400, max_minutes=20)
    assert (by_time.liters, by_time.minutes, by_time.capped_by) == (200, 20, "duration")
    exact = plan_watering(95, nominal_flow_lpm=10, max_liters=400, max_minutes=40)
    assert (exact.liters, exact.minutes, exact.capped_by) == (95, 10, None)


def test_ema_follows_formula_two():
    assert ema([10, 20, 20], alpha=0.5) == [10, 15, 17.5]
    with pytest.raises(ValueError):
        ema([1], alpha=0)


def test_hampel_filter_removes_single_spike():
    series = [40, 40.5, 41, 95, 41.5, 42, 42.5]
    cleaned = hampel_filter(series)
    assert cleaned[3] == pytest.approx(41.5)
    assert cleaned[:3] == series[:3]


def test_smoothing_is_not_triggered_by_spike():
    smoothed = smooth_series([30, 30, 30, 2, 30, 30], alpha=0.3)
    assert min(smoothed) == pytest.approx(30)


def test_linear_trend_and_forecast():
    trend = linear_trend([0, 1, 2, 3], [50, 49, 48, 47])
    assert trend.slope_per_hour == pytest.approx(-1)
    assert trend.r_squared == pytest.approx(1)
    assert hours_until(40, 47, trend.slope_per_hour) == pytest.approx(7)
    assert hours_until(40, 47, 0.2) is None
    assert hours_until(40, 39, -1) == 0


def test_plan_fact_tolerance_and_efficiency():
    assert plan_fact(100, 108, 10).within_tolerance
    off = plan_fact(100, 125, 10)
    assert (off.deviation_percent, off.within_tolerance) == (25, False)
    assert efficiency(6, 300) == 2.0
    assert efficiency(6, 0) is None


def test_leak_is_flow_outside_runs():
    run = Interval(T0, T0 + timedelta(minutes=30))
    flow = [(T0 + timedelta(minutes=10), 12.0), (T0 + timedelta(hours=2), 1.5)]
    leak = detect_leak(flow, [run], threshold_lpm=0.5)
    assert leak.code == "leak" and leak.params["flow"] == 1.5
    assert detect_leak(flow[:1], [run], 0.5) is None


def test_clog_uses_flow_or_volume():
    run = Interval(T0, T0 + timedelta(minutes=20))
    assert detect_clog(run, 100, nominal_flow_lpm=12, ratio=0.5).code == "clog"
    assert detect_clog(run, 220, nominal_flow_lpm=12, ratio=0.5) is None
    assert detect_clog(run, 220, 12, 0.5, flow_during_run=[3, 4]).code == "clog"


def test_sensor_fault_needs_enough_water_and_no_gain():
    run = Interval(T0, T0 + timedelta(minutes=20))
    assert detect_sensor_fault(run, 300, 400, 35, 35.5, 2, 10).code == "sensor_fault"
    assert detect_sensor_fault(run, 300, 400, 35, 40, 2, 10) is None
    assert detect_sensor_fault(run, 100, 400, 35, 35, 2, 10) is None
    # 300 L on a large zone should add only 1 %, so +0.7 % is acceptable.
    assert detect_sensor_fault(run, 300, 400, 35, 35.7, 2, 1) is None


def test_stuck_sensor():
    flat = [(T0 + timedelta(hours=i), 41.0) for i in range(12)]
    assert detect_stuck_sensor(flat).code == "stuck_sensor"
    alive = [(T0 + timedelta(hours=i), 41.0 + i % 3) for i in range(12)]
    assert detect_stuck_sensor(alive) is None


def test_schedule_draft_fits_limits():
    # 120 m² · 0.3 m · 0.05 %/h · 24 h · 10 = 432 L per day, 3024 L per week
    loss = daily_loss_liters(area_m2=120, root_depth_m=0.3, slope_per_hour=-0.05)
    assert loss == pytest.approx(432)
    draft = draft_schedule(loss, nominal_flow_lpm=12, max_liters=480, max_minutes=40)
    assert draft.days == [0, 1, 2, 3, 4, 5, 6]
    assert draft.planLiters == 432 and draft.planMinutes == 36
    assert draft.coveragePercent == 100
    scarce = draft_schedule(loss, nominal_flow_lpm=12, max_liters=200, max_minutes=40)
    assert scarce.planLiters == 200 and scarce.coveragePercent == pytest.approx(46.3)
    assert draft_schedule(0, 12, 400, 40) is None


def test_unit_conversion():
    assert units.volume(100, Units.IMPERIAL) == pytest.approx(26.42)
    assert units.area(100, Units.IMPERIAL) == pytest.approx(1076.4)
    assert units.temperature(25, Units.IMPERIAL) == 77
    assert units.liters_from(1, Units.IMPERIAL) == pytest.approx(3.785)
    assert units.volume(5, Units.METRIC) == 5
