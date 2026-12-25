from datetime import UTC, datetime, timedelta

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.api.auth import MAX_FAILURES, email_key
from app.api.deps import COOKIE_NAME, require_roles
from app.core.security import create_token, hash_password
from app.create_admin import create_admin
from app.models import AuditLog, Role, User

EMAIL = "asha@example.com"
PASSWORD = "correct horse battery"
API = "/api/v1/auth"


@pytest.fixture
def user(db):
    user = User(
        email=EMAIL,
        full_name="Asha Rao",
        password_hash=hash_password(PASSWORD),
        role=Role.EMPLOYEE,
    )
    db.add(user)
    db.commit()
    return user


def login(client, email=EMAIL, password=PASSWORD):
    return client.post(f"{API}/login", json={"email": email, "password": password})


def actions(db):
    return list(db.scalars(select(AuditLog.action).order_by(AuditLog.id)))


def test_login_then_me(client, db, user):
    response = login(client, email=" Asha@Example.com ")
    assert response.status_code == 200
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=strict" in cookie

    profile = client.get(f"{API}/me")
    assert profile.status_code == 200
    assert profile.json() == {
        "id": user.id,
        "email": EMAIL,
        "full_name": "Asha Rao",
        "role": "employee",
        "department_id": None,
    }
    assert actions(db) == ["login.succeeded"]


@pytest.mark.parametrize("reason", ["password", "email", "inactive"])
def test_failed_logins_look_the_same(client, db, user, reason):
    if reason == "inactive":
        user.is_active = False
        db.commit()
    response = login(
        client,
        email="nobody@example.com" if reason == "email" else EMAIL,
        password="wrong" if reason == "password" else PASSWORD,
    )
    assert response.status_code == 401
    assert response.json() == {"detail": "Email or password is incorrect"}
    assert "set-cookie" not in response.headers
    assert actions(db) == ["login.failed"]


def test_me_needs_a_valid_token(client, user):
    good = create_token(user.id, 1)
    header, claims, signature = good.split(".")
    other_claims = create_token(user.id + 1, 1).split(".")[1]
    bad_tokens = [
        "nonsense",
        f"{header}.{other_claims}.{signature}",  # changed user id
        create_token(user.id, 1, minutes=-1),  # expired
        create_token(user.id, 2),  # different session version
    ]
    assert client.get(f"{API}/me").status_code == 401
    for token in bad_tokens:
        headers = {"Cookie": f"{COOKIE_NAME}={token}"}
        assert client.get(f"{API}/me", headers=headers).status_code == 401
    headers = {"Cookie": f"{COOKIE_NAME}={good}"}
    assert client.get(f"{API}/me", headers=headers).status_code == 200


def test_deactivated_user_loses_access_at_once(client, db, user):
    login(client)
    user.is_active = False
    db.commit()
    assert client.get(f"{API}/me").status_code == 401


def test_logout_removes_the_cookie(client, db, user):
    login(client)
    assert client.post(f"{API}/logout").status_code == 204
    assert client.get(f"{API}/me").status_code == 401
    assert actions(db) == ["login.succeeded", "logout"]


def test_only_allowed_roles_pass(user):
    check = require_roles(Role.MANAGER, Role.ADMIN)
    with pytest.raises(HTTPException) as error:
        check(user)
    assert error.value.status_code == 403
    assert require_roles(Role.EMPLOYEE)(user) is user


def test_create_admin(client, db):
    admin = create_admin(db, "Admin@Example.com", "First Admin", PASSWORD)
    assert admin.role == Role.ADMIN
    assert PASSWORD not in admin.password_hash
    assert login(client, email="admin@example.com").status_code == 200
    assert actions(db) == ["user.created", "login.succeeded"]


@pytest.mark.parametrize(
    ("email", "password", "message"),
    [
        (EMAIL, PASSWORD, "already exists"),
        ("not-an-email", PASSWORD, "valid email"),
        ("new@example.com", "short", "12 to 128"),
    ],
)
def test_create_admin_refuses_bad_input(db, user, email, password, message):
    with pytest.raises(ValueError, match=message):
        create_admin(db, email, "Someone", password)


@pytest.mark.parametrize("email", [EMAIL, "nobody@example.com"])
def test_repeated_failures_are_blocked(client, user, email):
    for _ in range(MAX_FAILURES):
        assert login(client, email=email, password="wrong").status_code == 401
    assert login(client, email=email).status_code == 429
    assert login(client, email="other@example.com").status_code == 401


def test_a_successful_login_resets_the_count(client, user):
    for _ in range(MAX_FAILURES - 1):
        login(client, password="wrong")
    assert login(client).status_code == 200
    assert login(client, password="wrong").status_code == 401
    assert login(client).status_code == 200


def test_the_block_ends_after_a_while(client, db, user):
    for _ in range(MAX_FAILURES):
        db.add(
            AuditLog(
                action="login.failed",
                entity_type="user",
                details={"key": email_key(EMAIL)},
                created_at=datetime.now(UTC) - timedelta(minutes=16),
            )
        )
    db.commit()
    assert login(client).status_code == 200


def test_change_own_password(client, db, user):
    login(client)
    old_token = client.cookies[COOKIE_NAME]
    new = "an even better password"

    def change(current, chosen):
        body = {"current_password": current, "new_password": chosen}
        return client.post(f"{API}/password", json=body).status_code

    assert change("wrong", new) == 400
    assert change(PASSWORD, PASSWORD) == 400
    assert change(PASSWORD, "short") == 422
    assert change(PASSWORD, new) == 204
    assert actions(db)[-1] == "user.password_changed"
    assert client.get(f"{API}/me").status_code == 200  # this device stays signed in

    client.cookies.clear()
    headers = {"Cookie": f"{COOKIE_NAME}={old_token}"}
    assert client.get(f"{API}/me", headers=headers).status_code == 401
    assert login(client).status_code == 401
    assert login(client, password=new).status_code == 200
