"""Administration of user accounts and personal preferences."""

from bson import ObjectId
from pymongo.database import Database

from app.core.errors import ConflictError
from app.models.enums import Role
from app.repositories.base import Document
from app.repositories.entities import SessionRepository, UserRepository
from app.schemas.users import PreferencesUpdate, UserCreate, UserOut, UserUpdate
from app.services.auth_service import new_user_document
from app.services.common import partial_changes


class UserService:
    def __init__(self, db: Database) -> None:
        self.users = UserRepository(db)
        self.sessions = SessionRepository(db)

    def find_all(self, role: Role | None) -> list[UserOut]:
        query = {"role": role} if role else {}
        return [UserOut.from_document(u) for u in self.users.find(query, sort=[("username", 1)])]

    def get(self, user_id: ObjectId) -> UserOut:
        return UserOut.from_document(self.users.get_or_raise(user_id))

    def create(self, data: UserCreate) -> UserOut:
        fields = data.model_dump(exclude_none=True)
        role = Role(fields.pop("role"))
        return UserOut.from_document(self.users.insert(new_user_document(fields, role)))

    def update(self, user_id: ObjectId, data: UserUpdate, actor: Document) -> UserOut:
        changes = partial_changes(data)
        if user_id == actor["_id"] and changes.get("role", actor["role"]) != actor["role"]:
            raise ConflictError("own_role")
        return UserOut.from_document(self.users.update(user_id, changes))

    def update_preferences(self, actor: Document, data: PreferencesUpdate) -> UserOut:
        return UserOut.from_document(self.users.update(actor["_id"], partial_changes(data)))

    def delete(self, user_id: ObjectId, actor: Document) -> None:
        if user_id == actor["_id"]:
            raise ConflictError("own_account")
        self.users.delete(user_id)
        self.sessions.delete_for_user(user_id)
