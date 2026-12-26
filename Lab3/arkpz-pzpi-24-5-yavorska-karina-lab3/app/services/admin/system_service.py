"""State of the server and the database for the administrator."""

from pymongo.database import Database

from app.core.config import get_settings
from app.core.security import utc_now
from app.schemas.admin import CollectionStat, SystemInfo
from app.services.settings_service import SettingsService

APP_VERSION = "1.1.0"


class SystemService:
    def __init__(self, db: Database) -> None:
        self.db = db

    def info(self) -> SystemInfo:
        stats = self.db.command("dbStats")
        names = sorted(
            name for name in self.db.list_collection_names() if not name.startswith("system.")
        )
        return SystemInfo(
            version=APP_VERSION,
            serverTime=utc_now(),
            mongoVersion=self.db.client.server_info()["version"],
            dataSizeBytes=int(stats.get("dataSize", 0)),
            storageSizeBytes=int(stats.get("storageSize", 0)),
            collections=[
                CollectionStat(name=name, documents=self.db[name].estimated_document_count())
                for name in names
            ],
            schedulerEnabled=SettingsService(self.db).get().schedulerEnabled,
            llmConfigured=bool(get_settings().llm_api_key),
        )
