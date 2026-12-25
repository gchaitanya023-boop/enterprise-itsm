from datetime import UTC, datetime, timedelta

import jwt
from pwdlib import PasswordHash

from app.core.config import settings

ALGORITHM = "HS256"
hasher = PasswordHash.recommended()  # Argon2

# Checked when the email is unknown, so that both kinds of failed login take
# about the same time and do not reveal which emails exist.
DUMMY_HASH = hasher.hash("no-account-uses-this")


def hash_password(password: str) -> str:
    return hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    matches = hasher.verify(password, password_hash or DUMMY_HASH)
    return matches and password_hash is not None


def create_token(user_id: int, version: int, minutes: int | None = None) -> str:
    lifetime = settings.login_minutes if minutes is None else minutes
    claims = {
        "sub": str(user_id),
        "ver": version,
        "exp": datetime.now(UTC) + timedelta(minutes=lifetime),
    }
    return jwt.encode(claims, settings.jwt_secret, algorithm=ALGORITHM)


def read_token(token: str) -> tuple[int, int] | None:
    """Return (user id, session version), or None if the token is not valid."""
    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[ALGORITHM],
            options={"require": ["sub", "ver", "exp"]},
        )
        return int(claims["sub"]), int(claims["ver"])
    except (jwt.InvalidTokenError, TypeError, ValueError):
        return None
