"""Rights of a data subject (GDPR): access to own data and erasure.

Erasure deletes the profile and sessions. Operational records (watering
journal, audit) must stay for the history of the irrigation system, so the
user name in them is replaced by a pseudonym that cannot be linked back.
"""

import hashlib

from pymongo.database import Database

from app.core.errors import AuthError, ConflictError
from app.core.security import utc_now, verify_password
from app.models.enums import Role
from app.repositories.base import Document
from app.repositories.entities import SessionRepository, UserRepository
from app.schemas.common import to_plain
from app.services.admin.audit_service import AuditService

PROFILE_FIELDS = (
    "username",
    "fullName",
    "email",
    "role",
    "locale",
    "units",
    "timezone",
    "createdAt",
)


def pseudonym(user: Document) -> str:
    digest = hashlib.sha256(str(user["_id"]).encode()).hexdigest()[:10]
    return f"deleted-{digest}"


class PrivacyService:
    def __init__(self, db: Database) -> None:
        self.db = db
        self.users = UserRepository(db)
        self.sessions = SessionRepository(db)
        self.audit = AuditService(db)

    def export(self, user: Document) -> dict:
        """Everything the system stores about the user, in a portable form."""
        user_id = user["_id"]
        return to_plain(
            {
                "exportedAt": utc_now().isoformat(),
                "profile": {key: user.get(key) for key in PROFILE_FIELDS},
                "activeSessions": self.sessions.count({"userId": user_id}),
                "createdSchedules": list(
                    self.db.schedules.find({"createdBy": user_id}, {"name": 1, "zoneId": 1})
                ),
                "createdWaterings": list(
                    self.db.waterings.find(
                        {"createdBy": user_id}, {"zoneId": 1, "createdAt": 1, "status": 1}
                    ).limit(1000)
                ),
                "auditRecords": list(
                    self.db.audit_log.find({"actorId": user_id}, {"_id": 0, "actorId": 0})
                    .sort("at", -1)
                    .limit(1000)
                ),
            }
        )

    def erase(self, user: Document, password: str) -> str:
        """Delete the account after the password is confirmed; returns the pseudonym."""
        if not verify_password(password, user["passwordHash"]):
            raise AuthError("invalid_credentials")
        if user["role"] == Role.ADMIN and self.users.count({"role": Role.ADMIN}) <= 1:
            raise ConflictError("last_admin")
        alias = pseudonym(user)
        self.db.waterings.update_many(
            {"log.actor": user["username"]},
            {"$set": {"log.$[entry].actor": alias}},
            array_filters=[{"entry.actor": user["username"]}],
        )
        self.audit.anonymize_actor(user["_id"], alias)
        self.sessions.delete_for_user(user["_id"])
        self.users.delete(user["_id"])
        self.audit.record(None, "gdpr.erase", alias)
        return alias
