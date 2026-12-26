"""Business logic through the API: zone state, auto watering, scheduler,
anomalies, daily aggregates, efficiency, assistant and localization."""

from datetime import UTC, datetime, timedelta

from bson import ObjectId

from app.core.security import utc_now
from app.db.client import get_database
from app.services.scheduler_service import SchedulerService, local_slot
from tests.conftest import API, insert_series


def _state(client, headers, zone_id):
    response = client.get(f"{API}/zones/{zone_id}/state", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def test_state_uses_smoothing_and_formula(client, api, admin):
    zone = api.create_zone(admin)  # 100 m², depth 0.3, range 30..60, 400 L, 40 min, 10 L/min
    insert_series(zone["id"], "moisture", [36, 35, 34, 80, 33, 32, 31, 30], utc_now())
    state = _state(client, admin, zone["id"])
    assert state["readings"] == 8
    assert state["rawMoisture"] == 30
    assert 30 < state["smoothedMoisture"] < 34  # the spike 80 was removed
    assert state["trendPerHour"] < 0
    expected_need = 100 * 0.3 * (60 - state["smoothedMoisture"]) * 10
    assert abs(state["needLiters"] - expected_need) < 20  # smoothed value is rounded
    assert state["planLiters"] == 400 and state["cappedBy"] == "volume"


def test_recommendation_without_data_and_localized(client, api, admin):
    zone = api.create_zone(admin)
    url = f"{API}/zones/{zone['id']}/recommendation"
    uk = client.get(url, headers=admin).json()
    en = client.get(url, headers=admin | {"Accept-Language": "en"}).json()
    assert uk["decision"] == en["decision"] == "no_data"
    assert uk["reason"].startswith("Немає") and en["reason"].startswith("No moisture")


def test_auto_watering_creates_command_through_rules(client, api, admin, equipped_zone):
    zone, _ = equipped_zone
    insert_series(zone["id"], "moisture", [27, 26.5, 26, 25.5, 25], utc_now())
    response = client.post(f"{API}/zones/{zone['id']}/auto-watering", headers=admin)
    body = response.json()
    assert response.status_code == 200, response.text
    assert body["recommendation"]["decision"] == "water"
    assert body["status"] == "pending"
    watering = client.get(f"{API}/waterings/{body['wateringId']}", headers=admin).json()
    assert watering["type"] == "auto" and watering["planLiters"] == 400


def test_auto_watering_skips_moist_zone(client, api, admin, equipped_zone):
    zone, _ = equipped_zone
    insert_series(zone["id"], "moisture", [55, 55, 54.5, 54.5], utc_now())
    body = client.post(f"{API}/zones/{zone['id']}/auto-watering", headers=admin).json()
    assert body["recommendation"]["decision"] == "skip"
    assert body["wateringId"] is None


def test_auto_watering_respects_safety_rules(client, api, admin):
    zone = api.create_zone(admin)  # no device bound
    insert_series(zone["id"], "moisture", [20, 20, 20], utc_now())
    body = client.post(f"{API}/zones/{zone['id']}/auto-watering", headers=admin).json()
    assert body["status"] == "rejected"


def test_local_slot_uses_zone_time_zone():
    # 03:00 UTC on Monday 2026-06-01 is 06:00 in Kyiv (UTC+3 in summer).
    now = datetime(2026, 6, 1, 3, 0, 30, tzinfo=UTC)
    window = timedelta(minutes=2)
    assert local_slot(now, "Europe/Kyiv", [1], "06:00", window) == "2026-06-01T06:00"
    assert local_slot(now, "Europe/Kyiv", [2], "06:00", window) is None
    assert local_slot(now, "UTC", [1], "06:00", window) is None


def test_scheduler_creates_once_and_adapts_volume(client, api, admin, operator, equipped_zone):
    zone, _ = equipped_zone
    schedule = {
        "zoneId": zone["id"],
        "name": "Ранок",
        "days": [1],
        "startTime": "06:00",
        "planMinutes": 30,
        "planLiters": 300,
    }
    assert client.post(f"{API}/schedules", json=schedule, headers=operator).status_code == 201
    now = datetime(2026, 6, 1, 3, 0, 10, tzinfo=UTC)
    insert_series(
        zone["id"], "moisture", [57, 57, 57.5], now
    )  # need 100·0.3·(60−57)·10 ≈ 900 L, capped by 300
    service = SchedulerService(get_database())
    first = service.run_due(now)
    second = service.run_due(now + timedelta(seconds=30))
    assert (first.created, second.created, second.duplicates) == (1, 0, 1)
    command = get_database().waterings.find_one({"slot": "2026-06-01T06:00"})
    assert command["type"] == "scheduled"
    assert command["planLiters"] <= 300
    assert command["log"][0]["actor"] == "scheduler"


def test_scheduler_skips_when_soil_is_moist(client, api, admin, operator, equipped_zone):
    zone, _ = equipped_zone
    schedule = {
        "zoneId": zone["id"],
        "name": "Ранок",
        "days": [1],
        "startTime": "06:00",
        "planMinutes": 30,
        "planLiters": 300,
    }
    client.post(f"{API}/schedules", json=schedule, headers=operator)
    now = datetime(2026, 6, 1, 3, 0, 10, tzinfo=UTC)
    insert_series(zone["id"], "moisture", [61, 62, 61.5], now)
    result = SchedulerService(get_database()).run_due(now)
    assert result.skipped == 1
    skipped = get_database().waterings.find_one({"reasonCode": "skip_soil_moist"})
    assert skipped["status"] == "rejected" and skipped["log"][0]["event"] == "skipped"


def _finished_run(zone_id: str, start: datetime, minutes: int, used: float, plan: float = 300):
    get_database().waterings.insert_one(
        {
            "zoneId": ObjectId(zone_id),
            "deviceId": None,
            "scheduleId": None,
            "type": "manual",
            "status": "done",
            "createdAt": start,
            "planLiters": plan,
            "planMinutes": minutes,
            "usedLiters": used,
            "startedAt": start,
            "finishedAt": start + timedelta(minutes=minutes),
            "log": [{"at": start, "event": "created"}],
        }
    )


def test_anomalies_are_detected_once(client, api, admin, operator):
    zone = api.create_zone(admin)
    now = utc_now()
    start = now - timedelta(hours=6)
    _finished_run(zone["id"], start, 20, used=60)  # 3 L/min with nominal 10: clog
    insert_series(zone["id"], "flow", [0, 0, 2.0, 0], now)  # flow without a run: leak
    insert_series(zone["id"], "moisture", [35, 35, 35.5, 35.5, 35], start + timedelta(hours=2))
    first = client.post(f"{API}/alerts/analyze?hours=12", headers=operator).json()
    second = client.post(f"{API}/alerts/analyze?hours=12", headers=operator).json()
    assert first["new"] >= 2 and second["new"] == 0
    alerts = client.get(f"{API}/alerts", headers=operator | {"Accept-Language": "en"}).json()
    codes = {alert["code"] for alert in alerts}
    assert {"leak", "clog"} <= codes
    leak = next(alert for alert in alerts if alert["code"] == "leak")
    assert leak["message"].startswith("Possible leak")
    acked = client.post(f"{API}/alerts/{leak['id']}/ack", headers=operator).json()
    assert acked["acknowledged"] and acked["acknowledgedBy"] == "operator"


def test_sensor_fault_after_sufficient_watering(client, api, admin, operator):
    zone = api.create_zone(admin)
    start = utc_now() - timedelta(hours=5)
    _finished_run(zone["id"], start, 30, used=300)
    insert_series(zone["id"], "moisture", [40, 40.2, 40.1, 40.3, 40.2], start + timedelta(hours=2))
    client.post(f"{API}/alerts/analyze?hours=12", headers=operator)
    codes = [alert["code"] for alert in client.get(f"{API}/alerts", headers=operator).json()]
    assert "sensor_fault" in codes


def test_efficiency_and_daily_aggregates(client, api, admin):
    zone = api.create_zone(admin)
    day_start = datetime.combine(utc_now().date() - timedelta(days=1), datetime.min.time(), UTC)
    start = day_start + timedelta(hours=6)
    _finished_run(zone["id"], start, 30, used=330)
    insert_series(zone["id"], "moisture", [30, 31, 41, 42], start + timedelta(hours=2))
    rows = client.get(f"{API}/zones/{zone['id']}/efficiency?days=3", headers=admin).json()
    assert rows[0]["deviationPercent"] == 10.0 and rows[0]["withinTolerance"]
    assert rows[0]["moistureGain"] == 11.0
    rebuilt = client.post(f"{API}/admin/aggregates/rebuild", headers=admin).json()
    assert rebuilt["rows"] >= 1
    client.post(f"{API}/admin/aggregates/rebuild", headers=admin)  # idempotent
    daily = client.get(f"{API}/reports/zone-daily?zoneId={zone['id']}", headers=admin).json()
    assert len(daily) == 1
    assert daily[0]["liters"] == 330 and daily[0]["runs"] == 1 and daily[0]["readings"] == 4


def test_assistant_explains_with_rules_and_drafts(client, api, admin, operator):
    zone = api.create_zone(admin)
    insert_series(zone["id"], "moisture", [45, 44, 43, 42, 41, 40], utc_now())
    answer = client.post(f"{API}/zones/{zone['id']}/assistant", headers=operator).json()
    assert answer["source"] == "rules"
    assert "висихає" in answer["explanation"]
    draft = answer["draft"]
    assert draft["planLiters"] <= 400 and draft["planMinutes"] <= 40
    schedule = {"zoneId": zone["id"], "name": "Чернетка помічника"} | {
        key: draft[key] for key in ("days", "startTime", "planLiters", "planMinutes")
    }
    assert client.post(f"{API}/schedules", json=schedule, headers=operator).status_code == 201


def test_summary_in_imperial_units_and_sorting(client, api, admin):
    zone = api.create_zone(admin, name="Ягідник")
    api.create_zone(admin, name="Єнотова клумба")
    api.create_zone(admin, name="Газон")
    summary = client.get(
        f"{API}/zones/{zone['id']}/summary?units=imperial",
        headers=admin | {"Accept-Language": "en"},
    ).json()
    assert summary["areaUnit"] == "ft²" and summary["area"] == 1076.4
    assert summary["volumeUnit"] == "gal" and summary["flowUnit"] == "gal/min"
    assert summary["localTime"].endswith(("AM EEST", "PM EEST", "AM EET", "PM EET"))
    names = [z["name"] for z in client.get(f"{API}/zones", headers=admin).json()]
    # Ukrainian alphabet: Г … Є … Я (code point order would put Є first).
    assert names == ["Газон", "Єнотова клумба", "Ягідник"]
