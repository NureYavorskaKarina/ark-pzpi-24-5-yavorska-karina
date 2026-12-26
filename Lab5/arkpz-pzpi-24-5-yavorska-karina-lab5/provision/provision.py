"""Provisioning of a fresh installation; safe to run on every start.

1. If the database has no administrator, creates one from AQUAZONE_ADMIN_USER and
   AQUAZONE_ADMIN_PASSWORD (the password is checked by the same rules as in the API).
2. If there is no active TLS certificate, generates a self-signed one for
   AQUAZONE_PUBLIC_HOST and activates it, so Nginx can start with HTTPS at once.
   The administrator later replaces it through POST /admin/certificates/upload.

Usage inside the API container: ``python -m provision``.
"""

import os
import sys

from pydantic import ValidationError

from app.db.client import get_database
from app.models.enums import Role
from app.schemas.admin import CertificateRequest
from app.schemas.users import UserCreate
from app.services.admin.certificate_service import ACTIVE_NAME, CertificateService, cert_dir
from app.services.auth_service import new_user_document


def ensure_admin() -> str:
    users = get_database().users
    if users.count_documents({"role": Role.ADMIN}, limit=1):
        return "administrator exists"
    username = os.environ.get("AQUAZONE_ADMIN_USER", "")
    password = os.environ.get("AQUAZONE_ADMIN_PASSWORD", "")
    if not username or not password:
        return "no administrator: set AQUAZONE_ADMIN_USER and AQUAZONE_ADMIN_PASSWORD"
    try:
        data = UserCreate(
            username=username, fullName="Адміністратор", password=password, role=Role.ADMIN
        )
    except ValidationError as error:
        raise SystemExit(f"provision: bad administrator settings: {error}") from error
    fields = data.model_dump(exclude={"role"}, exclude_none=True)
    users.insert_one(new_user_document(fields, Role.ADMIN))
    return f"administrator '{username}' created"


def ensure_certificate() -> str:
    if (cert_dir() / f"{ACTIVE_NAME}.crt").exists():
        return "certificate exists"
    host = os.environ.get("AQUAZONE_PUBLIC_HOST", "localhost")
    service = CertificateService()
    # host.wokwi.internal is the name of this computer for an ESP32 running in Wokwi.
    alt_names = [name for name in ("localhost", "host.wokwi.internal") if name != host]
    info = service.generate_self_signed(CertificateRequest(commonName=host, altNames=alt_names))
    service.activate(info.name)
    return f"self-signed certificate for {host} activated, valid until {info.notAfter:%Y-%m-%d}"


def main() -> None:
    for step in (ensure_admin, ensure_certificate):
        print(f"provision: {step()}", file=sys.stderr)


if __name__ == "__main__":
    main()
