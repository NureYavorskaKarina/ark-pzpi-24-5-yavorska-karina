"""MongoDB connection and identifier helpers."""

from functools import lru_cache

from bson import ObjectId
from bson.errors import InvalidId
from pymongo import MongoClient
from pymongo.database import Database

from app.core.config import get_settings
from app.core.errors import AppError


@lru_cache
def get_client() -> MongoClient:
    """One client per process: it keeps its own connection pool."""
    settings = get_settings()
    return MongoClient(settings.mongo_uri, tz_aware=True, serverSelectionTimeoutMS=3000)


def get_database() -> Database:
    """Database of the application (name comes from settings)."""
    return get_client()[get_settings().db_name]


def parse_object_id(value: str) -> ObjectId:
    """Convert a path or body identifier to ``ObjectId`` or fail with 400."""
    try:
        return ObjectId(value)
    except (InvalidId, TypeError) as exc:
        raise AppError("invalid_id", value=value) from exc
