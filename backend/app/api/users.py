from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, DbSession, RecordId, require_roles
from app.core.audit import record
from app.core.security import hash_password
from app.models import STAFF, Department, Role, Team, User
from app.schemas.user import (
    PasswordReset,
    UserCreate,
    UserDetail,
    UserPage,
    UserUpdate,
)

PAGE_SIZE = 20

# Every route in this file is for administrators only.
router = APIRouter(
    prefix="/users",
    tags=["Users"],
    dependencies=[Depends(require_roles(Role.ADMIN))],
)


def find_user(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "User not found")
    return user


def check_department(db: Session, department_id: int | None):
    if department_id is not None and db.get(Department, department_id) is None:
        raise HTTPException(422, "That department does not exist")


def check_team(db: Session, team_id: int | None, role: Role):
    if team_id is None:
        return
    if role not in STAFF:
        raise HTTPException(422, "Only IT staff can belong to a support team")
    if db.get(Team, team_id) is None:
        raise HTTPException(422, "That team does not exist")


@router.get("", response_model=UserPage)
def list_users(
    db: DbSession,
    search: Annotated[str, Query(max_length=100, pattern=r"^[^\x00]*$")] = "",
    role: Role | None = None,
    active: bool | None = None,
    page: Annotated[int, Query(ge=1, le=100_000)] = 1,
):
    query = select(User)
    if term := search.strip():
        query = query.where(
            or_(
                User.full_name.icontains(term, autoescape=True),
                User.email.icontains(term, autoescape=True),
            )
        )
    if role is not None:
        query = query.where(User.role == role)
    if active is not None:
        query = query.where(User.is_active == active)

    total = db.scalar(select(func.count()).select_from(query.subquery()))
    items = db.scalars(
        query.order_by(User.full_name, User.id)
        .limit(PAGE_SIZE)
        .offset((page - 1) * PAGE_SIZE)
    ).all()
    return {"items": items, "total": total, "page_size": PAGE_SIZE}


@router.get("/{user_id}", response_model=UserDetail)
def get_user(user_id: RecordId, db: DbSession):
    return find_user(db, user_id)


@router.post("", response_model=UserDetail, status_code=201)
def create_user(body: UserCreate, db: DbSession, admin: CurrentUser):
    check_department(db, body.department_id)
    check_team(db, body.team_id, body.role)
    user = User(
        email=body.email,
        full_name=body.full_name,
        password_hash=hash_password(body.password),
        role=body.role,
        department_id=body.department_id,
        team_id=body.team_id,
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A user with that email already exists") from None
    record(db, admin, "user.created", user.id, role=body.role)
    db.commit()
    return user


@router.put("/{user_id}", response_model=UserDetail)
def update_user(user_id: RecordId, body: UserUpdate, db: DbSession, admin: CurrentUser):
    user = find_user(db, user_id)
    if user.id == admin.id and (body.role != user.role or not body.is_active):
        # Otherwise the last administrator could lock everyone out.
        raise HTTPException(
            400, "You cannot change your own role or deactivate yourself"
        )
    check_department(db, body.department_id)
    check_team(db, body.team_id, body.role)

    changes = {}
    for field, new in body.model_dump().items():
        old = getattr(user, field)
        if old != new:
            changes[field] = [old, new]
            setattr(user, field, new)
    if changes:
        record(db, admin, "user.updated", user.id, changes=changes)
        db.commit()
    return user


@router.post("/{user_id}/password", status_code=204)
def reset_password(
    user_id: RecordId, body: PasswordReset, db: DbSession, admin: CurrentUser
):
    user = find_user(db, user_id)
    user.password_hash = hash_password(body.password)
    user.session_version += 1  # signs the user out everywhere
    record(db, admin, "user.password_reset", user.id)
    db.commit()
