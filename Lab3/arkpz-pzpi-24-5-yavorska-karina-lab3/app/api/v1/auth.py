"""Registration, login, logout and the profile of the current user."""

from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.api.deps import CurrentUser, DbDep, get_bearer_token
from app.schemas.admin import GdprDeleteRequest
from app.schemas.users import LoginIn, PreferencesUpdate, RegisterIn, TokenOut, UserOut
from app.services.admin.audit_service import AuditService
from app.services.auth_service import AuthService
from app.services.privacy_service import PrivacyService
from app.services.user_service import UserService

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", status_code=status.HTTP_201_CREATED, response_model=TokenOut)
def register(body: RegisterIn, db: DbDep) -> TokenOut:
    """Create an account with the ``viewer`` role and log in."""
    return AuthService(db).register(body)


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, db: DbDep) -> TokenOut:
    return AuthService(db).login(body.username, body.password)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(token: Annotated[str, Depends(get_bearer_token)], db: DbDep) -> None:
    AuthService(db).logout(token)


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser) -> UserOut:
    return UserOut.from_document(user)


@router.patch("/me", response_model=UserOut)
def update_preferences(body: PreferencesUpdate, user: CurrentUser, db: DbDep) -> UserOut:
    """Change own name, language, units and time zone."""
    return UserService(db).update_preferences(user, body)


@router.get("/me/data")
def export_my_data(user: CurrentUser, db: DbDep) -> dict:
    """GDPR right of access: everything the system stores about the user."""
    AuditService(db).record(user, "gdpr.export", user["username"])
    return PrivacyService(db).export(user)


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_account(body: GdprDeleteRequest, user: CurrentUser, db: DbDep) -> None:
    """GDPR right to erasure: delete the account, pseudonymize journal records."""
    PrivacyService(db).erase(user, body.password)
