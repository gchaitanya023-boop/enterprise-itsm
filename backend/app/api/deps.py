from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, Path
from sqlalchemy.orm import Session

from app.core.security import read_token
from app.database.session import get_db
from app.models import Role, User
from app.schemas.user import MAX_ID

COOKIE_NAME = "itsm_session"

DbSession = Annotated[Session, Depends(get_db)]
RecordId = Annotated[int, Path(ge=1, le=MAX_ID)]


def optional_user(
    db: DbSession, token: Annotated[str | None, Cookie(alias=COOKIE_NAME)] = None
) -> User | None:
    claims = read_token(token) if token else None
    if claims is None:
        return None
    user_id, version = claims
    # Read from the database every time, so that deactivating a user or
    # resetting a password takes effect at once.
    user = db.get(User, user_id)
    if user is None or not user.is_active or user.session_version != version:
        return None
    return user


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
