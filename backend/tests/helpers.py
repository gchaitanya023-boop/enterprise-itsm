from fastapi.testclient import TestClient

from app.api.deps import COOKIE_NAME
from app.core.security import create_token
from app.main import app
from app.models import Role, User


def add_user(db, email, role=Role.EMPLOYEE, name="Someone"):
    user = User(email=email, full_name=name, password_hash="unused", role=role)
    db.add(user)
    db.commit()
    return user


def signed_in(user):
    token = create_token(user.id, user.session_version)
    return TestClient(app, cookies={COOKIE_NAME: token})
