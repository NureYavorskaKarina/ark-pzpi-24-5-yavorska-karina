"""Watering command life cycle between the user API and the IoT device API."""

from datetime import timedelta

from bson import ObjectId

from app.core.security import utc_now
from app.db.client import get_database
from tests.conftest import API


def _ack(client, device_headers, command_id, event, **extra):
    return client.post(
        f"{API}/device/commands/{command_id}/ack",
        json={"event": event, **extra},
        headers=device_headers,
    )


def test_full_cycle_and_plan_vs_fact(api, client, operator, equipped_zone) -> None:
    zone, device = equipped_zone
    command = api.command(operator, zone["id"], liters=200, minutes=20)
    assert command["status"] == "pending"

    poll = client.get(f"{API}/device/commands", headers=device).json()
    assert poll["start"]["commandId"] == command["id"]
    assert poll["start"]["valveChannel"] == 1
    assert _ack(client, device, command["id"], "started").json()["status"] == "running"
    done = _ack(client, device, command["id"], "finished", usedLiters=210).json()
    assert done["status"] == "done"
    assert [e["event"] for e in done["log"]] == ["created", "sent", "started", "finished"]

    report = client.get(f"{API}/reports/plan-vs-fact", headers=operator).json()
    assert report[0]["usedLiters"] == 210
    assert report[0]["deviationPercent"] == 5.0


def test_conflicting_command_is_rejected_and_logged(api, operator, equipped_zone) -> None:
    zone, _ = equipped_zone
    api.command(operator, zone["id"])
    second = api.command(operator, zone["id"])
    assert second["status"] == "rejected"
    assert second["reasonCode"] == "reject_zone_busy"
    assert second["log"][0]["note"] == "У зоні вже є незавершена команда"


def test_limits_and_low_water(api, operator, equipped_zone) -> None:
    zone, device = equipped_zone
    assert api.command(operator, zone["id"], liters=401)["reasonCode"] == "reject_volume_limit"
    api.send_level(device, 10, packet_id="lvl-low")
    assert api.command(operator, zone["id"])["reasonCode"] == "reject_low_level"


def test_stale_or_missing_level_blocks(api, admin, operator) -> None:
    device, _ = api.register_device(admin)
    zone = api.create_zone(admin, deviceId=device["id"], valveChannel=2)
    assert api.command(operator, zone["id"])["reasonCode"] == "reject_no_level"
    old = utc_now() - timedelta(hours=3)
    get_database().readings.insert_one(
        {
            "time": old,
            "value": 90.0,
            "meta": {"deviceId": ObjectId(device["id"]), "code": "TANK-1", "type": "level"},
        }
    )
    assert api.command(operator, zone["id"])["reasonCode"] == "reject_level_stale"


def test_pump_is_shared_by_device_zones(api, client, admin, operator, equipped_zone) -> None:
    zone, device = equipped_zone
    devices = client.get(f"{API}/devices", headers=admin).json()
    other = api.create_zone(admin, "Сусідня", deviceId=devices[0]["id"], valveChannel=2)
    first = api.command(operator, zone["id"])
    client.get(f"{API}/device/commands", headers=device)
    _ack(client, device, first["id"], "started")
    assert api.command(operator, other["id"])["reasonCode"] == "reject_pump_busy"


def test_cancel_only_before_sending(api, client, operator, equipped_zone) -> None:
    zone, device = equipped_zone
    command = api.command(operator, zone["id"])
    client.get(f"{API}/device/commands", headers=device)
    response = client.post(f"{API}/waterings/{command['id']}/cancel", headers=operator)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "invalid_transition"


def test_stop_request_reaches_device(api, client, operator, equipped_zone) -> None:
    zone, device = equipped_zone
    command = api.command(operator, zone["id"])
    client.get(f"{API}/device/commands", headers=device)
    _ack(client, device, command["id"], "started")
    stop = client.post(
        f"{API}/waterings/{command['id']}/stop", json={"reason": "Витік"}, headers=operator
    )
    assert stop.json()["stopRequested"] is True
    poll = client.get(f"{API}/device/commands", headers=device).json()
    assert poll["stop"] == [command["id"]] and poll["start"] is None
    stopped = _ack(client, device, command["id"], "stopped", usedLiters=30).json()
    assert stopped["status"] == "stopped"


def test_device_cannot_touch_foreign_command(api, client, admin, operator, equipped_zone) -> None:
    zone, _ = equipped_zone
    _, stranger = api.register_device(admin, serial="ESP32-0002")
    command = api.command(operator, zone["id"])
    assert _ack(client, stranger, command["id"], "started").status_code == 403


def test_finish_requires_volume(api, client, operator, equipped_zone) -> None:
    zone, device = equipped_zone
    command = api.command(operator, zone["id"])
    assert _ack(client, device, command["id"], "finished").status_code == 422


def test_telemetry_packet_is_idempotent(api, client, admin, equipped_zone) -> None:
    zone, device = equipped_zone
    client.post(
        f"{API}/zones/{zone['id']}/sensors", json={"code": "M-1", "type": "moisture"}, headers=admin
    )
    packet = {
        "packetId": "p-42",
        "firmware": "1.0.1",
        "readings": [
            {"code": "M-1", "type": "moisture", "value": 41.5},
            {"code": "TANK-1", "type": "level", "value": 77},
        ],
    }
    first = client.post(f"{API}/device/telemetry", json=packet, headers=device).json()
    again = client.post(f"{API}/device/telemetry", json=packet, headers=device).json()
    assert first == {"accepted": 2, "duplicate": False}
    assert again == {"accepted": 0, "duplicate": True}
    readings = client.get(f"{API}/readings?type=moisture&zoneId={zone['id']}", headers=admin).json()
    assert [r["value"] for r in readings] == [41.5]


def test_unknown_sensor_and_bad_values(client, equipped_zone) -> None:
    _, device = equipped_zone
    unknown = {"packetId": "p-1", "readings": [{"code": "X-9", "type": "moisture", "value": 40}]}
    assert client.post(f"{API}/device/telemetry", json=unknown, headers=device).status_code == 422
    impossible = {
        "packetId": "p-2",
        "readings": [{"code": "TANK-1", "type": "level", "value": 140}],
    }
    assert (
        client.post(f"{API}/device/telemetry", json=impossible, headers=device).status_code == 422
    )


def test_device_token_checks(api, client, admin) -> None:
    device, headers = api.register_device(admin)
    assert (
        client.get(f"{API}/device/commands", headers={"X-Device-Token": "bad"}).status_code == 401
    )
    rotated = client.post(f"{API}/devices/{device['id']}/token", headers=admin).json()
    assert client.get(f"{API}/device/commands", headers=headers).status_code == 401
    new_headers = {"X-Device-Token": rotated["deviceToken"]}
    client.patch(f"{API}/devices/{device['id']}", json={"status": "disabled"}, headers=admin)
    response = client.get(f"{API}/device/commands", headers=new_headers)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "device_disabled"


def test_device_reports_local_run(client, api, admin, equipped_zone):
    zone, device_headers = equipped_zone
    client.post(
        f"{API}/zones/{zone['id']}/sensors", json={"code": "M-1", "type": "moisture"}, headers=admin
    )
    report = {
        "moistureCode": "M-1",
        "planLiters": 80,
        "planMinutes": 8,
        "usedLiters": 79.5,
        "durationS": 470,
        "result": "finished",
    }
    response = client.post(f"{API}/device/local-waterings", json=report, headers=device_headers)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["type"] == "local" and body["status"] == "done"
    assert [entry["event"] for entry in body["log"]] == ["started", "finished"]
    failed = client.post(
        f"{API}/device/local-waterings",
        json=report | {"result": "failed", "note": "no_flow", "usedLiters": 0.4},
        headers=device_headers,
    ).json()
    assert failed["status"] == "stopped" and failed["reasonCode"] == "device_failed"
    unknown = client.post(
        f"{API}/device/local-waterings",
        json=report | {"moistureCode": "X-9"},
        headers=device_headers,
    )
    assert unknown.status_code == 422
