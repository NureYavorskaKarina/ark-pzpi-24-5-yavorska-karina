"""User administration (administrator only)."""

from fastapi import APIRouter, status

from app.api.deps import AdminUser, DbDep
from app.db.client import parse_object_id
from app.models.enums import Role
from app.schemas.users import UserCreate, UserOut, UserUpdate
from app.services.user_service import UserService

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=list[UserOut])
def list_users(_: AdminUser, db: DbDep, role: Role | None = None) -> list[UserOut]:
    return UserService(db).find_all(role)


@router.get("/{user_id}", response_model=UserOut)
def get_user(user_id: str, _: AdminUser, db: DbDep) -> UserOut:
    return UserService(db).get(parse_object_id(user_id))


@router.post("", status_code=status.HTTP_201_CREATED, response_model=UserOut)
def create_user(body: UserCreate, _: AdminUser, db: DbDep) -> UserOut:
    return UserService(db).create(body)


@router.patch("/{user_id}", response_model=UserOut)
def update_user(user_id: str, body: UserUpdate, admin: AdminUser, db: DbDep) -> UserOut:
    return UserService(db).update(parse_object_id(user_id), body, admin)


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(user_id: str, admin: AdminUser, db: DbDep) -> None:
    UserService(db).delete(parse_object_id(user_id), admin)
