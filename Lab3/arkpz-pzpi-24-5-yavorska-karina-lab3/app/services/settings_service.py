"""Business settings stored in MongoDB so that they change without a restart.

Defaults come from environment variables (``Settings``) and from the model;
the document ``settings/business`` keeps only the values an administrator set.
"""

from pymongo.database import Database

from app.core.config import get_settings
from app.schemas.settings import BusinessSettings, BusinessSettingsUpdate
from app.services.common import partial_changes

DOCUMENT_ID = "business"


class SettingsService:
    def __init__(self, db: Database) -> None:
        self.collection = db.settings

    def get(self) -> BusinessSettings:
        stored = self.collection.find_one({"_id": DOCUMENT_ID}) or {}
        stored.pop("_id", None)
        return BusinessSettings(**(_environment_defaults() | stored))

    def update(self, data: BusinessSettingsUpdate) -> BusinessSettings:
        changes = partial_changes(data)
        self.collection.update_one({"_id": DOCUMENT_ID}, {"$set": changes}, upsert=True)
        return self.get()

    def reset(self) -> BusinessSettings:
        self.collection.delete_one({"_id": DOCUMENT_ID})
        return self.get()

    def replace(self, values: dict) -> BusinessSettings:
        """Store a full set of values (used by import and restore)."""
        validated = BusinessSettings(**values).model_dump()
        self.collection.replace_one({"_id": DOCUMENT_ID}, validated, upsert=True)
        return self.get()


def _environment_defaults() -> dict:
    settings = get_settings()
    return {
        "minTankLevelPercent": settings.min_tank_level_percent,
        "levelMaxAgeMinutes": settings.level_max_age_minutes,
        "schedulerEnabled": settings.scheduler_enabled,
    }
