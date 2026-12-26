"""Registration, login and access tokens of users."""

from datetime import timedelta

from pymongo.database import Database

from app.core.config import get_settings
from app.core.errors import AuthError
from app.core.security import (
    DUMMY_PASSWORD_HASH,
    hash_password,
    new_token,
    token_digest,
    utc_now,
    verify_password,
)
from app.models.enums import Role
from app.repositories.base import Document
from app.repositories.entities import SessionRepository, UserRepository
from app.schemas.users import RegisterIn, TokenOut, UserOut


class AuthService:
    def __init__(self, db: Database) -> None:
        self.users = UserRepository(db)
        self.sessions = SessionRepository(db)

    def register(self, data: RegisterIn) -> TokenOut:
        """Self-registration always creates a read-only ``viewer``."""
        user = self.users.insert(new_user_document(data.model_dump(exclude_none=True), Role.VIEWER))
        return self._open_session(user)

    def login(self, username: str, password: str) -> TokenOut:
        user = self.users.by_username(username)
        # Verify against a dummy hash for unknown users to keep timing equal.
        stored = user["passwordHash"] if user else DUMMY_PASSWORD_HASH
        if not verify_password(password, stored) or user is None:
            raise AuthError("invalid_credentials")
        return self._open_session(user)

    def logout(self, token: str) -> None:
        self.sessions.delete_by_digest(token_digest(token))

    def user_by_token(self, token: str) -> Document:
        """Resolve the owner of a valid token or raise 401."""
        session = self.sessions.active_by_digest(token_digest(token), utc_now())
        user = self.users.get(session["userId"]) if session else None
        if user is None:
            raise AuthError("token_invalid")
        return user

    def _open_session(self, user: Document) -> TokenOut:
        token = new_token()
        now = utc_now()
        expires_at = now + timedelta(hours=get_settings().session_hours)
        self.sessions.insert(
            {
                "userId": user["_id"],
                "tokenHash": token_digest(token),
                "createdAt": now,
                "expiresAt": expires_at,
            }
        )
        return TokenOut(accessToken=token, expiresAt=expires_at, user=UserOut.from_document(user))


def new_user_document(fields: Document, role: Role) -> Document:
    """Build a user document: the password is replaced by its hash."""
    password = fields.pop("password")
    return fields | {"role": role, "passwordHash": hash_password(password), "createdAt": utc_now()}
