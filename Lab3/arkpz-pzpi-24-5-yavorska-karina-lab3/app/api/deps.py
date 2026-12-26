"""Shared FastAPI dependencies: database, current user, roles, current device."""

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pymongo.database import Database

from app.core.errors import AuthError, ForbiddenError
from app.db.client import get_database
from app.models.enums import Role
from app.repositories.base import Document
from app.services.auth_service import AuthService
from app.services.device_service import DeviceService

bearer_scheme = HTTPBearer(auto_error=False, description="Token from POST /auth/login")

DbDep = Annotated[Database, Depends(get_database)]
BearerCredentials = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)]


def get_bearer_token(credentials: BearerCredentials) -> str:
    if credentials is None:
        raise AuthError("not_authenticated")
    return credentials.credentials


def get_current_user(token: Annotated[str, Depends(get_bearer_token)], db: DbDep) -> Document:
    """Resolve the user from ``Authorization: Bearer <token>``."""
    return AuthService(db).user_by_token(token)


CurrentUser = Annotated[Document, Depends(get_current_user)]


def require_roles(*roles: Role) -> Callable[[Document], Document]:
    """Dependency factory: allow the request only for the listed roles."""

    def checker(user: CurrentUser) -> Document:
        if user["role"] not in roles:
            raise ForbiddenError()
        return user

    return checker


AdminUser = Annotated[Document, Depends(require_roles(Role.ADMIN))]
OperatorUser = Annotated[Document, Depends(require_roles(Role.ADMIN, Role.OPERATOR))]
FieldUser = Annotated[Document, Depends(require_roles(Role.ADMIN, Role.OPERATOR, Role.TECHNICIAN))]


def get_locale(request: Request) -> str:
    """Language chosen by the locale middleware from ``Accept-Language``."""
    return getattr(request.state, "locale", "uk")


LocaleDep = Annotated[str, Depends(get_locale)]


def get_current_device(
    db: DbDep,
    x_device_token: Annotated[
        str | None, Header(description="Token issued on registration")
    ] = None,
) -> Document:
    """Resolve the IoT device from the ``X-Device-Token`` header."""
    return DeviceService(db).authenticate(x_device_token)


CurrentDevice = Annotated[Document, Depends(get_current_device)]
