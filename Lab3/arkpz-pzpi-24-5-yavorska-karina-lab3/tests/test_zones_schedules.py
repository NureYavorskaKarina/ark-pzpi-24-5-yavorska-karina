"""Zones, sensors, device binding and schedules."""

from tests.conftest import API


def test_create_and_filter_zones(api, client, operator) -> None:
    api.create_zone(operator, "Сад", soil="clay")
    api.create_zone(operator, "Газон", soil="sand", active=False)
    names = [z["name"] for z in client.get(f"{API}/zones?active=true", headers=operator).json()]
    assert names == ["Сад"]
    by_soil = client.get(f"{API}/zones?soil=sand&soil=clay", headers=operator).json()
    assert [z["name"] for z in by_soil] == ["Газон", "Сад"]


def test_moisture_range_validated(client, operator) -> None:
    body = {
        "name": "Z",
        "soil": "loam",
        "areaM2": 10,
        "moisture": {"min": 60, "max": 30},
        "limits": {"maxLiters": 10, "maxMinutes": 5},
        "nominalFlowLpm": 1,
    }
    response = client.post(f"{API}/zones", json=body, headers=operator)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_duplicate_zone_name(api, client, operator) -> None:
    api.create_zone(operator, "Сад")
    body = {
        "name": "Сад",
        "soil": "loam",
        "areaM2": 10,
        "moisture": {"min": 30, "max": 60},
        "limits": {"maxLiters": 10, "maxMinutes": 5},
        "nominalFlowLpm": 1,
    }
    assert client.post(f"{API}/zones", json=body, headers=operator).status_code == 409


def test_valve_channel_rules(api, client, admin) -> None:
    device, _ = api.register_device(admin)
    zone = api.create_zone(admin, "A", deviceId=device["id"], valveChannel=1)
    other = api.create_zone(admin, "B")
    url = f"{API}/zones/{other['id']}/device"
    taken = client.put(url, json={"deviceId": device["id"], "valveChannel": 1}, headers=admin)
    assert taken.status_code == 409
    missing = client.put(url, json={"deviceId": device["id"], "valveChannel": 9}, headers=admin)
    assert missing.status_code == 422
    # Rebinding a zone to its own channel is not a conflict.
    same = client.put(
        f"{API}/zones/{zone['id']}/device",
        json={"deviceId": device["id"], "valveChannel": 1},
        headers=admin,
    )
    assert same.status_code == 200


def test_sensor_codes_are_unique(api, client, admin) -> None:
    first = api.create_zone(admin, "A")
    second = api.create_zone(admin, "B")
    sensor = {"code": "M-1", "type": "moisture"}
    assert (
        client.post(f"{API}/zones/{first['id']}/sensors", json=sensor, headers=admin).status_code
        == 201
    )
    response = client.post(f"{API}/zones/{second['id']}/sensors", json=sensor, headers=admin)
    assert response.status_code == 409
    removed = client.delete(f"{API}/zones/{first['id']}/sensors/M-1", headers=admin)
    assert removed.json()["sensors"] == []


def test_technician_adds_sensor_but_not_zone(api, client) -> None:
    tech = api.create_user("tech", "technician")
    admin = api.create_user("boss", "admin")
    zone = api.create_zone(admin, "A")
    sensor = {"code": "M-7", "type": "moisture"}
    assert (
        client.post(f"{API}/zones/{zone['id']}/sensors", json=sensor, headers=tech).status_code
        == 201
    )
    assert client.delete(f"{API}/zones/{zone['id']}", headers=tech).status_code == 403


def test_schedule_respects_zone_limits(api, client, operator) -> None:
    zone = api.create_zone(operator, "A")
    body = {
        "zoneId": zone["id"],
        "name": "Ранок",
        "days": [5, 1, 1],
        "startTime": "06:00",
        "planMinutes": 20,
        "planLiters": 200,
    }
    created = client.post(f"{API}/schedules", json=body, headers=operator)
    assert created.status_code == 201
    assert created.json()["days"] == [1, 5]
    too_long = client.patch(
        f"{API}/schedules/{created.json()['id']}", json={"planMinutes": 41}, headers=operator
    )
    assert too_long.status_code == 422
    assert too_long.json()["error"]["code"] == "exceeds_limits"


def test_zone_with_history_cannot_be_deleted(api, client, admin, equipped_zone) -> None:
    zone, _ = equipped_zone
    api.command(admin, zone["id"])
    response = client.delete(f"{API}/zones/{zone['id']}", headers=admin)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "zone_has_history"
