"""Administration: settings, backups, export/import, certificates, audit, GDPR."""

from app.core.security import utc_now
from tests.conftest import API, PASSWORD, insert_series


def test_admin_endpoints_need_admin_role(client, operator):
    for path in ("/admin/settings", "/admin/backups", "/admin/audit", "/admin/system"):
        assert client.get(f"{API}{path}", headers=operator).status_code == 403


def test_settings_change_business_rule(client, api, admin, operator, equipped_zone):
    zone, _ = equipped_zone  # tank level 90 %
    changed = client.patch(
        f"{API}/admin/settings", json={"minTankLevelPercent": 95}, headers=admin
    ).json()
    assert changed["minTankLevelPercent"] == 95
    rejected = api.command(operator, zone["id"])
    assert rejected["status"] == "rejected" and rejected["reasonCode"] == "reject_low_level"
    client.post(f"{API}/admin/settings/reset", headers=admin)
    client.post(f"{API}/waterings/{rejected['id']}/cancel", headers=operator)
    assert api.command(operator, zone["id"])["status"] == "pending"


def test_settings_validation(client, admin):
    response = client.patch(f"{API}/admin/settings", json={"emaAlpha": 0.9}, headers=admin)
    assert response.status_code == 422


def test_backup_and_restore_round_trip(client, api, admin):
    zone = api.create_zone(admin, name="До копії")
    insert_series(zone["id"], "moisture", [40, 41, 42], utc_now())
    backup = client.post(f"{API}/admin/backups", headers=admin).json()
    assert backup["collections"]["zones"] == 1 and backup["collections"]["readings"] == 3

    client.delete(f"{API}/zones/{zone['id']}", headers=admin)
    api.create_zone(admin, name="Після копії")
    restored = client.post(f"{API}/admin/backups/{backup['name']}/restore", headers=admin)
    assert restored.status_code == 200, restored.text

    # Sessions are not part of a backup: the admin logs in again.
    headers = api.create_user("admin2", "admin")
    names = [z["name"] for z in client.get(f"{API}/zones", headers=headers).json()]
    assert names == ["До копії"]
    readings = client.get(f"{API}/readings?zoneId={zone['id']}", headers=headers).json()
    assert len(readings) == 3


def test_backup_download_upload_and_bad_names(client, admin):
    backup = client.post(f"{API}/admin/backups", headers=admin).json()
    download = client.get(f"{API}/admin/backups/{backup['name']}", headers=admin)
    assert download.status_code == 200 and download.content[:2] == b"\x1f\x8b"
    uploaded = client.post(
        f"{API}/admin/backups/upload",
        content=download.content,
        headers=admin | {"Content-Type": "application/gzip"},
    )
    assert uploaded.status_code == 201
    broken = client.post(f"{API}/admin/backups/upload", content=b"not a backup", headers=admin)
    assert broken.status_code == 422
    assert client.get(f"{API}/admin/backups/..%2Fsecret", headers=admin).status_code in (400, 404)
    assert len(client.get(f"{API}/admin/backups", headers=admin).json()) == 2


def test_config_export_import_is_idempotent(client, api, admin, operator, equipped_zone):
    zone, _ = equipped_zone
    schedule = {
        "zoneId": zone["id"],
        "name": "Ранок",
        "days": [1, 3],
        "startTime": "06:00",
        "planMinutes": 20,
        "planLiters": 200,
    }
    client.post(f"{API}/schedules", json=schedule, headers=operator)
    exported = client.get(f"{API}/admin/export/config", headers=admin).json()
    assert exported["zones"][0]["deviceSerial"] == "ESP32-0001"
    assert "tokenHash" not in str(exported)

    exported["zones"][0]["limits"]["maxLiters"] = 350
    exported["zones"].append(
        exported["zones"][0] | {"name": "Нова зона", "valveChannel": 2, "sensors": []}
    )
    result = client.post(f"{API}/admin/import/config", json=exported, headers=admin).json()
    assert result["zonesUpdated"] == 1 and result["zonesCreated"] == 1
    assert result["schedulesUpdated"] == 1 and result["settingsApplied"]
    again = client.post(f"{API}/admin/import/config", json=exported, headers=admin).json()
    assert again["zonesCreated"] == 0 and again["zonesUpdated"] == 2
    updated = client.get(f"{API}/zones/{zone['id']}", headers=admin).json()
    assert updated["limits"]["maxLiters"] == 350


def test_config_import_reports_errors(client, admin):
    result = client.post(
        f"{API}/admin/import/config", json={"format": "other", "version": 1}, headers=admin
    ).json()
    assert result["errors"]


def test_readings_csv_export_and_import(client, api, admin):
    device, device_headers = api.register_device(admin)
    zone = api.create_zone(admin, deviceId=device["id"], valveChannel=1)
    client.post(
        f"{API}/zones/{zone['id']}/sensors", json={"code": "M-1", "type": "moisture"}, headers=admin
    )
    packet = {
        "packetId": "p1",
        "readings": [{"code": "M-1", "type": "moisture", "value": 41.5}],
    }
    client.post(f"{API}/device/telemetry", json=packet, headers=device_headers)
    csv_text = client.get(f"{API}/admin/export/readings.csv", headers=admin).text
    lines = csv_text.strip().splitlines()
    assert lines[0] == "time,deviceSerial,zone,code,type,value"
    assert "ESP32-0001" in lines[1] and "41.5" in lines[1]

    extra = "\n".join([lines[0], lines[1].replace("41.5", "43.0"), "bad,row,,M-1,moisture,x"])
    result = client.post(
        f"{API}/admin/import/readings", content=extra.encode(), headers=admin
    ).json()
    assert result["accepted"] == 1 and result["skipped"] == 1


def test_certificates_lifecycle(client, admin):
    created = client.post(
        f"{API}/admin/certificates/self-signed",
        json={"commonName": "aquazone.local", "altNames": ["localhost"], "days": 20},
        headers=admin,
    )
    assert created.status_code == 201, created.text
    info = created.json()
    assert info["selfSigned"] and info["status"] == "expiring"
    assert set(info["altNames"]) == {"aquazone.local", "localhost"}
    active = client.post(f"{API}/admin/certificates/{info['name']}/activate", headers=admin)
    assert active.json()["active"]
    deleting = client.delete(f"{API}/admin/certificates/{info['name']}", headers=admin)
    assert deleting.status_code == 409


def test_certificate_upload_checks_key(client, admin):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    from app.services.admin.certificate_service import cert_dir

    generated = client.post(
        f"{API}/admin/certificates/self-signed", json={"commonName": "a.local"}, headers=admin
    ).json()
    pem = (cert_dir() / f"{generated['name']}.crt").read_text()
    other_key = ec.generate_private_key(ec.SECP256R1()).private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    body = {"certificatePem": pem, "privateKeyPem": other_key.decode()}
    response = client.post(f"{API}/admin/certificates/upload", json=body, headers=admin)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "cert_key_mismatch"


def test_audit_and_system_info(client, admin):
    client.post(f"{API}/admin/backups", headers=admin)
    records = client.get(f"{API}/admin/audit?action=backup.create", headers=admin).json()
    assert records and records[0]["actor"] == "admin"
    system = client.get(f"{API}/admin/system", headers=admin).json()
    names = {item["name"] for item in system["collections"]}
    assert {"zones", "readings", "audit_log", "alerts"} <= names


def test_gdpr_export_and_erasure(client, api, admin, operator, equipped_zone):
    zone, _ = equipped_zone
    api.command(operator, zone["id"])
    data = client.get(f"{API}/auth/me/data", headers=operator).json()
    assert data["profile"]["username"] == "operator"
    assert len(data["createdWaterings"]) == 1

    wrong = client.request(
        "DELETE", f"{API}/auth/me", json={"password": "wrong-password"}, headers=operator
    )
    assert wrong.status_code == 401
    erased = client.request(
        "DELETE", f"{API}/auth/me", json={"password": PASSWORD}, headers=operator
    )
    assert erased.status_code == 204
    assert client.get(f"{API}/auth/me", headers=operator).status_code == 401
    journal = client.get(f"{API}/waterings", headers=admin).json()[0]["log"]
    assert journal[0]["actor"].startswith("deleted-")


def test_last_admin_cannot_erase_self(client, admin):
    response = client.request(
        "DELETE", f"{API}/auth/me", json={"password": PASSWORD}, headers=admin
    )
    assert response.status_code == 409
