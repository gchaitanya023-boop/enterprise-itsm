from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy import select

from app.api.deps import COOKIE_NAME, CurrentUser, DbSession, OptionalUser
from app.core.config import settings
from app.core.security import create_token, verify_password
from app.models import AuditLog, User
from app.schemas.user import LoginRequest, UserOut

router = APIRouter(prefix="/auth", tags=["Authentication"])

COOKIE = {
    "key": COOKIE_NAME,
    "path": "/api",
    "httponly": True,  # page scripts cannot read it
    "samesite": "strict",  # other websites cannot send it
    "secure": settings.cookie_secure,
}


@router.post("/login", response_model=UserOut)
def login(body: LoginRequest, request: Request, response: Response, db: DbSession):
    user = db.scalar(select(User).where(User.email == body.email))
    password_ok = verify_password(body.password, user.password_hash if user else None)
    success = password_ok and user.is_active

    db.add(
        AuditLog(
            actor_id=user.id if success else None,
            action="login.succeeded" if success else "login.failed",
            entity_type="user",
            entity_id=user.id if user else None,
            details={"ip": request.client.host if request.client else None},
        )
    )
    db.commit()

    if not success:
        # The same message for every reason, so attackers learn nothing.
        raise HTTPException(401, "Email or password is incorrect")

    response.set_cookie(
        value=create_token(user.id, user.session_version),
        max_age=settings.login_minutes * 60,
        **COOKIE,
    )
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
