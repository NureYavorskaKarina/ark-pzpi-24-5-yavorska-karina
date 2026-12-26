"""Authentication, roles and localized errors."""

from tests.conftest import API, PASSWORD


def test_register_creates_viewer(client) -> None:
    body = {"username": "anna", "fullName": "Анна", "password": PASSWORD}
    response = client.post(f"{API}/auth/register", json=body)
    assert response.status_code == 201
    assert response.json()["user"]["role"] == "viewer"
    assert "passwordHash" not in response.json()["user"]


def test_duplicate_username_conflict(client) -> None:
    body = {"username": "anna", "fullName": "Анна", "password": PASSWORD}
    client.post(f"{API}/auth/register", json=body)
    response = client.post(f"{API}/auth/register", json=body)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "duplicate"


def test_wrong_password_is_localized(client, api) -> None:
    api.create_user("anna", "viewer")
    body = {"username": "anna", "password": "wrong-password"}
    uk = client.post(f"{API}/auth/login", json=body)
    en = client.post(f"{API}/auth/login", json=body, headers={"Accept-Language": "en-US,en;q=0.9"})
    assert uk.status_code == en.status_code == 401
    assert uk.json()["error"]["message"] == "Неправильний логін або пароль"
    assert en.json()["error"]["message"] == "Incorrect username or password"
    assert en.headers["Content-Language"] == "en"


def test_logout_invalidates_token(client, admin) -> None:
    assert client.get(f"{API}/auth/me", headers=admin).status_code == 200
    assert client.post(f"{API}/auth/logout", headers=admin).status_code == 204
    assert client.get(f"{API}/auth/me", headers=admin).status_code == 401


def test_missing_token(client) -> None:
    response = client.get(f"{API}/zones")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"


def test_viewer_cannot_create_zone(api, client) -> None:
    viewer = api.create_user("viewer", "viewer")
    response = client.post(f"{API}/zones", json={}, headers=viewer)
    assert response.status_code in (403, 422)
    body = {
        "name": "Z",
        "soil": "loam",
        "areaM2": 10,
        "moisture": {"min": 30, "max": 60},
        "limits": {"maxLiters": 10, "maxMinutes": 5},
        "nominalFlowLpm": 1,
    }
    assert client.post(f"{API}/zones", json=body, headers=viewer).status_code == 403


def test_only_admin_manages_users(api, client, admin, operator) -> None:
    assert client.get(f"{API}/users", headers=operator).status_code == 403
    users = client.get(f"{API}/users", headers=admin).json()
    assert [u["username"] for u in users] == ["admin", "operator"]


def test_admin_cannot_change_own_role(client, admin) -> None:
    me = client.get(f"{API}/auth/me", headers=admin).json()
    response = client.patch(f"{API}/users/{me['id']}", json={"role": "viewer"}, headers=admin)
    assert response.status_code == 409


def test_user_changes_own_preferences(client, operator) -> None:
    body = {"locale": "en", "units": "imperial", "timezone": "Europe/Warsaw"}
    response = client.patch(f"{API}/auth/me", json=body, headers=operator)
    assert response.status_code == 200
    assert response.json()["units"] == "imperial"


def test_invalid_object_id(client, admin) -> None:
    response = client.get(f"{API}/zones/not-an-id", headers=admin)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_id"
