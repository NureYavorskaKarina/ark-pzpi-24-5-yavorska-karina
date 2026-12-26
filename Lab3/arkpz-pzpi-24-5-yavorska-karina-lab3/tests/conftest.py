"""Test fixtures: a real MongoDB test database and a helper API client.

The database name comes from ``AQUAZONE_TEST_DB_NAME`` (default
``aquazone_test``); it is dropped and recreated before every test.
"""

import os
import shutil
import tempfile

os.environ["AQUAZONE_DB_NAME"] = os.environ.get("AQUAZONE_TEST_DB_NAME", "aquazone_test")
# Background jobs would race with the tests; they call the services directly.
os.environ["AQUAZONE_SCHEDULER"] = "0"
os.environ["AQUAZONE_LLM_API_KEY"] = ""
os.environ["AQUAZONE_DATA_DIR"] = tempfile.mkdtemp(prefix="aquazone-test-")

from collections.abc import Iterator
from datetime import timedelta

import pytest
from bson import ObjectId
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.security import hash_password, utc_now
from app.db.client import get_client, get_database
from app.db.schema import init_database
from app.main import app

PASSWORD = "Secret-Water-42"
API = "/api/v1"


@pytest.fixture(autouse=True)
def fresh_database() -> Iterator[None]:
    shutil.rmtree(get_settings().data_dir, ignore_errors=True)
    get_client().drop_database(get_settings().db_name)
    init_database(get_database())
    yield


class Api:
    """Small wrapper over the test client for common scenarios."""

    def __init__(self, client: TestClient) -> None:
        self.client = client

    def create_user(self, username: str, role: str) -> dict[str, str]:
        """Insert a user directly and return authorization headers."""
        get_database().users.insert_one(
            {
                "username": username,
                "fullName": username.title(),
                "role": role,
                "passwordHash": hash_password(PASSWORD),
                "locale": "uk",
                "units": "metric",
                "timezone": "Europe/Kyiv",
                "createdAt": utc_now(),
            }
        )
        response = self.client.post(
            f"{API}/auth/login", json={"username": username, "password": PASSWORD}
        )
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['accessToken']}"}

    def register_device(self, admin: dict, serial: str = "ESP32-0001") -> tuple[dict, dict]:
        body = {
            "serial": serial,
            "name": "Test node",
            "valveChannels": 4,
            "levelSensorCode": "TANK-1",
        }
        response = self.client.post(f"{API}/devices", json=body, headers=admin)
        assert response.status_code == 201, response.text
        data = response.json()
        return data["device"], {"X-Device-Token": data["deviceToken"]}

    def create_zone(self, headers: dict, name: str = "Теплиця", **extra: object) -> dict:
        body = {
            "name": name,
            "soil": "loam",
            "areaM2": 100,
            "moisture": {"min": 30, "max": 60},
            "limits": {"maxLiters": 400, "maxMinutes": 40},
            "nominalFlowLpm": 10,
            **extra,
        }
        response = self.client.post(f"{API}/zones", json=body, headers=headers)
        assert response.status_code == 201, response.text
        return response.json()

    def send_level(self, device_headers: dict, value: float, packet_id: str = "lvl-1") -> None:
        packet = {
            "packetId": packet_id,
            "readings": [{"code": "TANK-1", "type": "level", "value": value}],
        }
        response = self.client.post(f"{API}/device/telemetry", json=packet, headers=device_headers)
        assert response.status_code == 200, response.text

    def command(self, headers: dict, zone_id: str, liters: float = 100, minutes: int = 10) -> dict:
        body = {"zoneId": zone_id, "planLiters": liters, "planMinutes": minutes}
        response = self.client.post(f"{API}/waterings", json=body, headers=headers)
        assert response.status_code == 201, response.text
        return response.json()


TEST_DEVICE_ID = ObjectId("000000000000000000000001")


def insert_series(zone_id: str, sensor_type: str, values: list[float], end, step_minutes=60):
    """Readings of a zone ending at ``end``, one every ``step_minutes``."""
    count = len(values)
    documents = [
        {
            "time": end - timedelta(minutes=step_minutes * (count - 1 - index)),
            "meta": {
                "deviceId": TEST_DEVICE_ID,
                "zoneId": ObjectId(zone_id),
                "type": sensor_type,
                "code": f"{sensor_type}-1",
            },
            "value": value,
        }
        for index, value in enumerate(values)
    ]
    get_database().readings.insert_many(documents)


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def api(client: TestClient) -> Api:
    return Api(client)


@pytest.fixture
def admin(api: Api) -> dict:
    return api.create_user("admin", "admin")


@pytest.fixture
def operator(api: Api) -> dict:
    return api.create_user("operator", "operator")


@pytest.fixture
def equipped_zone(api: Api, admin: dict) -> tuple[dict, dict]:
    """A zone bound to channel 1 of a device that reported a full tank."""
    device, device_headers = api.register_device(admin)
    zone = api.create_zone(admin, deviceId=device["id"], valveChannel=1)
    api.send_level(device_headers, 90)
    return zone, device_headers
