import hashlib
import hmac
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import COOKIE_NAME, CurrentUser, DbSession, OptionalUser
from app.core.audit import record
from app.core.config import settings
from app.core.security import create_token, hash_password, verify_password
from app.models import AuditLog, User
from app.schemas.user import LoginRequest, PasswordChange, UserOut

router = APIRouter(prefix="/auth", tags=["Authentication"])

COOKIE = {
    "key": COOKIE_NAME,
    "path": "/api",
    "httponly": True,  # page scripts cannot read it
    "samesite": "strict",  # other websites cannot send it
    "secure": settings.cookie_secure,
}

MAX_FAILURES = 5
LOCK_MINUTES = 15


def email_key(email: str) -> str:
    """A code that stands for the email, so that attempts can be counted without
    storing what was typed. People sometimes type a password there by mistake."""
    secret = settings.jwt_secret.encode()
    return hmac.new(secret, email.encode(), hashlib.sha256).hexdigest()[:32]


def too_many_failures(db: Session, key: str) -> bool:
    """Unknown emails are counted too, so the limit does not reveal real accounts."""
    same_key = AuditLog.details["key"].astext == key
    last_success = (
        select(func.coalesce(func.max(AuditLog.id), 0))
        .where(AuditLog.action == "login.succeeded", same_key)
        .scalar_subquery()
    )
    failures = db.scalar(
        select(func.count())
        .select_from(AuditLog)
        .where(
            AuditLog.action == "login.failed",
            AuditLog.created_at > datetime.now(UTC) - timedelta(minutes=LOCK_MINUTES),
            AuditLog.id > last_success,
            same_key,
        )
    )
    return failures >= MAX_FAILURES


def set_login_cookie(response: Response, user: User):
    response.set_cookie(
        value=create_token(user.id, user.session_version),
        max_age=settings.login_minutes * 60,
        **COOKIE,
    )


@router.post("/login", response_model=UserOut)
def login(body: LoginRequest, request: Request, response: Response, db: DbSession):
    key = email_key(body.email)
    if too_many_failures(db, key):
        raise HTTPException(
            429, f"Too many failed attempts. Try again in {LOCK_MINUTES} minutes."
        )

    user = db.scalar(select(User).where(User.email == body.email))
    password_ok = verify_password(body.password, user.password_hash if user else None)
    success = password_ok and user.is_active

    db.add(
        AuditLog(
            actor_id=user.id if success else None,
            action="login.succeeded" if success else "login.failed",
            entity_type="user",
            entity_id=user.id if user else None,
            details={
                "ip": request.client.host if request.client else None,
                "key": key,
            },
        )
    )
    db.commit()

    if not success:
        # The same message for every reason, so attackers learn nothing.
        raise HTTPException(401, "Email or password is incorrect")

    set_login_cookie(response, user)
    return user


@router.post("/logout", status_code=204)
def logout(response: Response, db: DbSession, user: OptionalUser):
    if user:
        db.add(
            AuditLog(
                actor_id=user.id, action="logout", entity_type="user", entity_id=user.id
            )
        )
        db.commit()
    response.delete_cookie(**COOKIE)


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser):
    return user


@router.post("/password", status_code=204)
def change_password(
    body: PasswordChange, response: Response, db: DbSession, user: CurrentUser
):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(400, "The current password is incorrect")
    if body.new_password == body.current_password:
        raise HTTPException(400, "Choose a password that is different")
    user.password_hash = hash_password(body.new_password)
    user.session_version += 1  # signs out every other device
    record(db, user, "user.password_changed", user.id)
    db.commit()
    set_login_cookie(response, user)  # keeps this device signed in
