"""Users, authentication and personal preferences."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.models.enums import Role, Units
from app.schemas.common import ApiModel, DocumentModel

Username = Annotated[str, Field(min_length=3, max_length=40, pattern=r"^[A-Za-z0-9_.-]+$")]
Password = Annotated[str, Field(min_length=8, max_length=100)]
Email = Annotated[str, Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=120)]
FullName = Annotated[str, Field(min_length=1, max_length=120)]
Locale = Literal["uk", "en"]
TimeZone = Annotated[str, Field(min_length=1, max_length=64, examples=["Europe/Kyiv"])]


class RegisterIn(ApiModel):
    username: Username
    fullName: FullName
    email: Email | None = None
    password: Password
    locale: Locale = "uk"
    units: Units = Units.METRIC
    timezone: TimeZone = "Europe/Kyiv"


class UserCreate(RegisterIn):
    """Created by an administrator, who also chooses the role."""

    role: Role


class UserUpdate(ApiModel):
    fullName: FullName | None = None
    email: Email | None = None
    role: Role | None = None


class PreferencesUpdate(ApiModel):
    """Settings a user can change for themself."""

    fullName: FullName | None = None
    locale: Locale | None = None
    units: Units | None = None
    timezone: TimeZone | None = None


class LoginIn(ApiModel):
    username: str = Field(max_length=40)
    password: str = Field(max_length=100)


class UserOut(DocumentModel):
    username: str
    fullName: str
    email: str | None = None
    role: Role
    locale: Locale
    units: Units
    timezone: str
    createdAt: datetime


class TokenOut(BaseModel):
    accessToken: str
    tokenType: str = "bearer"
    expiresAt: datetime
    user: UserOut
