"""Backups of the whole database into gzip-compressed Extended JSON files.

Format: the first line is a header with the format name, version and the
number of documents per collection; every next line is
``{"c": <collection>, "d": <document>}`` in canonical Extended JSON, which
keeps ObjectId, dates and number types exactly.

Restore reads and checks the whole file before it touches the database, then
recreates every collection with its validator and indexes and inserts the
documents. Sessions are not backed up: after a restore users log in again.
"""

import gzip
import json
import re
from datetime import datetime
from pathlib import Path

from bson import json_util
from bson.json_util import CANONICAL_JSON_OPTIONS
from pymongo.database import Database

from app.core.config import get_settings
from app.core.errors import AppError, NotFoundError
from app.core.security import utc_now
from app.db.schema import init_database
from app.schemas.admin import BackupInfo, RestoreResult

FORMAT = "aquazone-backup"
VERSION = 1
SKIPPED_COLLECTIONS = {"sessions"}
NAME_PATTERN = re.compile(r"^aquazone-\d{8}-\d{6}(-\d+)?\.json\.gz$")


def backup_dir() -> Path:
    path = Path(get_settings().data_dir) / "backups"
    path.mkdir(parents=True, exist_ok=True)
    return path


class BackupService:
    def __init__(self, db: Database) -> None:
        self.db = db

    def create(self) -> BackupInfo:
        path = self._new_path(utc_now())
        names = sorted(set(self.db.list_collection_names()) - SKIPPED_COLLECTIONS)
        names = [name for name in names if not name.startswith("system.")]
        counts = {name: self.db[name].count_documents({}) for name in names}
        header = {
            "format": FORMAT,
            "version": VERSION,
            "createdAt": utc_now().isoformat(),
            "database": self.db.name,
            "collections": counts,
        }
        with gzip.open(path, "wt", encoding="utf-8") as stream:
            stream.write(json.dumps(header) + "\n")
            for name in names:
                for document in self.db[name].find():
                    line = {"c": name, "d": document}
                    stream.write(json_util.dumps(line, json_options=CANONICAL_JSON_OPTIONS) + "\n")
        return self._info(path)

    def find_all(self) -> list[BackupInfo]:
        files = sorted(backup_dir().glob("aquazone-*.json.gz"), reverse=True)
        return [self._info(path) for path in files]

    def path_of(self, name: str) -> Path:
        """Resolve a backup name safely (no path traversal) or raise 404."""
        if not NAME_PATTERN.match(name):
            raise AppError("invalid_backup_name", status_code=400, name=name)
        path = backup_dir() / name
        if not path.is_file():
            raise NotFoundError("backup")
        return path

    def delete(self, name: str) -> None:
        self.path_of(name).unlink()

    def save_uploaded(self, content: bytes) -> BackupInfo:
        """Store a backup file sent by an administrator after checking its header."""
        path = self._new_path(utc_now())
        path.write_bytes(content)
        try:
            self._read(path)
        except AppError:
            path.unlink()
            raise
        return self._info(path)

    def restore(self, name: str) -> RestoreResult:
        header, documents = self._read(self.path_of(name))
        for collection in header["collections"]:
            self.db.drop_collection(collection)
        init_database(self.db)
        restored = {}
        for collection, items in documents.items():
            if items:
                self.db[collection].insert_many(items, ordered=False)
            restored[collection] = len(items)
        return RestoreResult(name=name, collections=restored)

    @staticmethod
    def _read(path: Path) -> tuple[dict, dict[str, list]]:
        try:
            with gzip.open(path, "rt", encoding="utf-8") as stream:
                header = json.loads(stream.readline())
                if header.get("format") != FORMAT or header.get("version") != VERSION:
                    raise AppError("invalid_backup", status_code=422)
                documents: dict[str, list] = {name: [] for name in header["collections"]}
                for line in stream:
                    item = json_util.loads(line)
                    documents[item["c"]].append(item["d"])
        except (OSError, ValueError, KeyError) as error:
            raise AppError("invalid_backup", status_code=422) from error
        for name, count in header["collections"].items():
            if len(documents[name]) != count:
                raise AppError("invalid_backup", status_code=422)
        return header, documents

    @staticmethod
    def _new_path(moment: datetime) -> Path:
        base = f"aquazone-{moment:%Y%m%d-%H%M%S}"
        path = backup_dir() / f"{base}.json.gz"
        suffix = 1
        while path.exists():
            path = backup_dir() / f"{base}-{suffix}.json.gz"
            suffix += 1
        return path

    @staticmethod
    def _info(path: Path) -> BackupInfo:
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            header = json.loads(stream.readline())
        return BackupInfo(
            name=path.name,
            createdAt=datetime.fromisoformat(header["createdAt"]),
            sizeBytes=path.stat().st_size,
            collections=header["collections"],
        )
