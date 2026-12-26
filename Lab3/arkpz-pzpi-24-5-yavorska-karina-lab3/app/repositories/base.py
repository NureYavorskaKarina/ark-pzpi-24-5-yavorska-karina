"""Generic repository: CRUD operations over one MongoDB collection."""

from typing import Any

from bson import ObjectId
from pymongo import ReturnDocument
from pymongo.collection import Collection
from pymongo.database import Database

from app.core.errors import NotFoundError

Document = dict[str, Any]
Sort = list[tuple[str, int]]


class BaseRepository:
    """Shared operations; subclasses set ``collection_name`` and ``entity_name``."""

    collection_name: str
    entity_name: str

    def __init__(self, db: Database) -> None:
        self.db = db
        self.collection: Collection = db[self.collection_name]

    def get(self, entity_id: ObjectId) -> Document | None:
        """Return a document by ``_id`` or ``None``."""
        return self.collection.find_one({"_id": entity_id})

    def get_or_raise(self, entity_id: ObjectId) -> Document:
        """Return a document by ``_id`` or raise 404."""
        document = self.get(entity_id)
        if document is None:
            raise NotFoundError(self.entity_name)
        return document

    def find(
        self,
        query: Document | None = None,
        sort: Sort | None = None,
        limit: int = 0,
        skip: int = 0,
        projection: Document | None = None,
        collation: Document | None = None,
    ) -> list[Document]:
        """Return documents matching ``query`` with ordering and paging.

        ``collation`` makes string sorting follow the rules of a language.
        """
        cursor = self.collection.find(
            query or {}, projection, skip=skip, limit=limit, collation=collation
        )
        if sort:
            cursor = cursor.sort(sort)
        return list(cursor)

    def count(self, query: Document | None = None) -> int:
        return self.collection.count_documents(query or {})

    def exists(self, query: Document) -> bool:
        """Cheap existence check that stops at the first match."""
        return self.collection.count_documents(query, limit=1) > 0

    def insert(self, document: Document) -> Document:
        """Insert a document and return it with the generated ``_id``."""
        document["_id"] = self.collection.insert_one(document).inserted_id
        return document

    def update(self, entity_id: ObjectId, changes: Document) -> Document:
        """Apply ``$set`` with ``changes`` and return the updated document."""
        return self.update_raw({"_id": entity_id}, {"$set": changes})

    def update_raw(self, query: Document, update: Document) -> Document:
        """Apply an arbitrary update to one document or raise 404."""
        document = self.collection.find_one_and_update(
            query, update, return_document=ReturnDocument.AFTER
        )
        if document is None:
            raise NotFoundError(self.entity_name)
        return document

    def delete(self, entity_id: ObjectId) -> None:
        """Delete a document by ``_id`` or raise 404."""
        if self.collection.delete_one({"_id": entity_id}).deleted_count == 0:
            raise NotFoundError(self.entity_name)
