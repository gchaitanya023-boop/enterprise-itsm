from typing import Annotated

from fastapi import Cookie, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.security import read_token
from app.database.session import get_db
from app.models import Role, User

COOKIE_NAME = "itsm_session"

DbSession = Annotated[Session, Depends(get_db)]


def optional_user(
    db: DbSession, token: Annotated[str | None, Cookie(alias=COOKIE_NAME)] = None
) -> User | None:
    user_id = read_token(token) if token else None
    user = db.get(User, user_id) if user_id is not None else None
    # Read from the database every time, so deactivating a user works at once.
    return user if user and user.is_active else None


OptionalUser = Annotated[User | None, Depends(optional_user)]


def current_user(user: OptionalUser) -> User:
    if user is None:
        raise HTTPException(401, "Please sign in")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def require_roles(*roles: Role):
    """Protect a route: dependencies=[Depends(require_roles(Role.ADMIN))]"""

    def check(user: CurrentUser) -> User:
        if user.role not in roles:
            raise HTTPException(403, "You do not have permission to do this")
        return user

    return check
