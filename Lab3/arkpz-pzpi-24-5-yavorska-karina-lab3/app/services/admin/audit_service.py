"""Audit journal of administrative actions and operations on personal data (GDPR)."""

from datetime import datetime

from bson import ObjectId
from pymongo.database import Database

from app.core.security import utc_now
from app.repositories.base import Document
from app.repositories.entities import AuditRepository
from app.schemas.admin import AuditOut


class AuditService:
    def __init__(self, db: Database) -> None:
        self.records = AuditRepository(db)

    def record(
        self, actor: Document | None, action: str, target: str = "", **details: object
    ) -> None:
        self.records.insert(
            {
                "at": utc_now(),
                "actor": actor["username"] if actor else "system",
                "actorId": actor["_id"] if actor else None,
                "action": action,
                "target": target,
                "details": details,
            }
        )

    def find_all(
        self,
        actor: str | None,
        action: str | None,
        date_from: datetime | None,
        limit: int,
    ) -> list[AuditOut]:
        query: Document = {}
        if actor:
            query["actor"] = actor
        if action:
            query["action"] = action
        if date_from:
            query["at"] = {"$gte": date_from}
        found = self.records.find(query, sort=[("at", -1)], limit=limit)
        return [AuditOut.from_document(record) for record in found]

    def anonymize_actor(self, user_id: ObjectId, alias: str) -> int:
        """Replace the name of a deleted user in the journal by a pseudonym."""
        result = self.records.collection.update_many(
            {"actorId": user_id}, {"$set": {"actor": alias, "actorId": None}}
        )
        return result.modified_count
