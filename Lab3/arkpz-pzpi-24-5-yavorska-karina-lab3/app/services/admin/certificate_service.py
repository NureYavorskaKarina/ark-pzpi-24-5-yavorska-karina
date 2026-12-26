"""TLS certificates of the server: generation, upload, activation, expiry check.

Files live in ``<data_dir>/certs``: ``<name>.crt`` and ``<name>.key``. The
active pair is copied to ``server.crt`` and ``server.key``, which the reverse
proxy (Nginx) reads. Private keys are written with permissions 600.
"""

import hashlib
import re
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from app.core.config import get_settings
from app.core.errors import AppError, ConflictError, NotFoundError
from app.schemas.admin import CertificateInfo, CertificateRequest, CertificateUpload

ACTIVE_NAME = "server"
EXPIRING_DAYS = 30
NAME_PATTERN = re.compile(r"^[a-z0-9-]{1,80}$")


def cert_dir() -> Path:
    path = Path(get_settings().data_dir) / "certs"
    path.mkdir(parents=True, exist_ok=True)
    return path


class CertificateService:
    def generate_self_signed(self, request: CertificateRequest) -> CertificateInfo:
        """EC P-256 key and a self-signed certificate (for tests and local HTTPS)."""
        key = ec.generate_private_key(ec.SECP256R1())
        subject = x509.Name(
            [
                x509.NameAttribute(NameOID.COMMON_NAME, request.commonName),
                x509.NameAttribute(NameOID.ORGANIZATION_NAME, "AquaZone"),
            ]
        )
        now = datetime.now(UTC)
        alt_names = [x509.DNSName(name) for name in [request.commonName, *request.altNames]]
        certificate = (
            x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(subject)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=1))
            .not_valid_after(now + timedelta(days=request.days))
            .add_extension(x509.SubjectAlternativeName(alt_names), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .sign(key, hashes.SHA256())
        )
        key_pem = key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
        return self._store(certificate, key_pem)

    def upload(self, data: CertificateUpload) -> CertificateInfo:
        """Accept a certificate issued by a CA (e.g. Let's Encrypt) with its key."""
        try:
            certificate = x509.load_pem_x509_certificate(data.certificatePem.encode())
            key = serialization.load_pem_private_key(data.privateKeyPem.encode(), password=None)
        except ValueError as error:
            raise AppError("cert_invalid", status_code=422) from error
        if _public_bytes(key.public_key()) != _public_bytes(certificate.public_key()):
            raise AppError("cert_key_mismatch", status_code=422)
        return self._store(certificate, data.privateKeyPem.encode())

    def find_all(self) -> list[CertificateInfo]:
        active = self._active_fingerprint()
        infos = [
            _info(path.stem, _load(path), active)
            for path in sorted(cert_dir().glob("*.crt"))
            if path.stem != ACTIVE_NAME
        ]
        return sorted(infos, key=lambda info: info.notAfter, reverse=True)

    def activate(self, name: str) -> CertificateInfo:
        cert_path, key_path = self._paths(name)
        shutil.copyfile(cert_path, cert_dir() / f"{ACTIVE_NAME}.crt")
        shutil.copyfile(key_path, cert_dir() / f"{ACTIVE_NAME}.key")
        (cert_dir() / f"{ACTIVE_NAME}.key").chmod(0o600)
        return _info(name, _load(cert_path), self._active_fingerprint())

    def delete(self, name: str) -> None:
        cert_path, key_path = self._paths(name)
        if _fingerprint(_load(cert_path)) == self._active_fingerprint():
            raise ConflictError("cert_active")
        cert_path.unlink()
        key_path.unlink(missing_ok=True)

    def _store(self, certificate: x509.Certificate, key_pem: bytes) -> CertificateInfo:
        common_name = _common_name(certificate) or "certificate"
        slug = re.sub(r"[^a-z0-9]+", "-", common_name.lower()).strip("-")[:40] or "certificate"
        name = f"{slug}-{certificate.not_valid_before_utc:%Y%m%d%H%M%S}"
        (cert_dir() / f"{name}.crt").write_bytes(
            certificate.public_bytes(serialization.Encoding.PEM)
        )
        key_path = cert_dir() / f"{name}.key"
        key_path.write_bytes(key_pem)
        key_path.chmod(0o600)
        return _info(name, certificate, self._active_fingerprint())

    @staticmethod
    def _paths(name: str) -> tuple[Path, Path]:
        if not NAME_PATTERN.match(name) or name == ACTIVE_NAME:
            raise AppError("invalid_cert_name", status_code=400, name=name)
        cert_path = cert_dir() / f"{name}.crt"
        if not cert_path.is_file():
            raise NotFoundError("certificate")
        return cert_path, cert_dir() / f"{name}.key"

    @staticmethod
    def _active_fingerprint() -> str | None:
        path = cert_dir() / f"{ACTIVE_NAME}.crt"
        return _fingerprint(_load(path)) if path.is_file() else None


def _load(path: Path) -> x509.Certificate:
    return x509.load_pem_x509_certificate(path.read_bytes())


def _public_bytes(public_key) -> bytes:
    return public_key.public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )


def _fingerprint(certificate: x509.Certificate) -> str:
    der = certificate.public_bytes(serialization.Encoding.DER)
    return hashlib.sha256(der).hexdigest()


def _common_name(certificate: x509.Certificate) -> str | None:
    names = certificate.subject.get_attributes_for_oid(NameOID.COMMON_NAME)
    return str(names[0].value) if names else None


def _info(name: str, certificate: x509.Certificate, active: str | None) -> CertificateInfo:
    try:
        san = certificate.extensions.get_extension_for_class(x509.SubjectAlternativeName)
        alt_names = san.value.get_values_for_type(x509.DNSName)
    except x509.ExtensionNotFound:
        alt_names = []
    days_left = (certificate.not_valid_after_utc - datetime.now(UTC)).days
    status = "expired" if days_left < 0 else "expiring" if days_left <= EXPIRING_DAYS else "valid"
    fingerprint = _fingerprint(certificate)
    return CertificateInfo(
        name=name,
        subject=certificate.subject.rfc4514_string(),
        issuer=certificate.issuer.rfc4514_string(),
        altNames=alt_names,
        notBefore=certificate.not_valid_before_utc,
        notAfter=certificate.not_valid_after_utc,
        daysLeft=days_left,
        selfSigned=certificate.issuer == certificate.subject,
        sha256=fingerprint,
        active=fingerprint == active,
        status=status,
    )
