import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.api.deps import COOKIE_NAME
from app.core.security import create_token
from app.main import app
from app.models import AuditLog, Department, Role, User

USERS = "/api/v1/users"
DEPARTMENTS = "/api/v1/departments"
AUDIT = "/api/v1/audit-logs"
NEW_USER = {
    "email": "Meera@Example.com",
    "full_name": "Meera Iyer",
    "password": "temporary password",
    "role": "agent",
    "department_id": None,
}


def add_user(db, email, role=Role.EMPLOYEE, name="Someone"):
    user = User(email=email, full_name=name, password_hash="unused", role=role)
    db.add(user)
    db.commit()
    return user


def signed_in(user):
    token = create_token(user.id, user.session_version)
    return TestClient(app, cookies={COOKIE_NAME: token})


@pytest.fixture
def boss(client, db):
    return add_user(db, "boss@example.com", Role.ADMIN, "The Boss")


@pytest.fixture
def admin(boss):
    return signed_in(boss)


def last_audit(db):
    return db.scalars(select(AuditLog).order_by(AuditLog.id.desc())).first()


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", USERS),
        ("POST", USERS),
        ("GET", f"{USERS}/1"),
        ("PUT", f"{USERS}/1"),
        ("POST", f"{USERS}/1/password"),
        ("GET", DEPARTMENTS),
        ("POST", DEPARTMENTS),
        ("PUT", f"{DEPARTMENTS}/1"),
        ("GET", AUDIT),
    ],
)
def test_only_administrators_are_allowed(client, db, method, path):
    assert client.request(method, path, json={}).status_code == 401
    for role in (Role.EMPLOYEE, Role.AGENT, Role.MANAGER):
        user = add_user(db, f"{role}@example.com", role)
        assert signed_in(user).request(method, path, json={}).status_code == 403


def test_new_user_can_sign_in(client, admin, boss, db):
    response = admin.post(USERS, json=NEW_USER)
    assert response.status_code == 201
    assert response.json()["email"] == "meera@example.com"
    assert "password" not in response.text

    entry = last_audit(db)
    assert (entry.action, entry.actor_id) == ("user.created", boss.id)
    assert entry.details == {"role": "agent"}

    credentials = {"email": NEW_USER["email"], "password": NEW_USER["password"]}
    assert client.post("/api/v1/auth/login", json=credentials).status_code == 200


def test_duplicate_email_is_refused(admin):
    assert admin.post(USERS, json=NEW_USER).status_code == 201
    response = admin.post(USERS, json=NEW_USER)
    assert response.status_code == 409
    assert admin.get(USERS).json()["total"] == 2


@pytest.mark.parametrize(
    "change",
    [
        {"email": "wrong"},
        {"full_name": "  "},
        {"password": "short"},
        {"role": "king"},
        {"department_id": 999},
    ],
)
def test_bad_details_are_refused(admin, change):
    assert admin.post(USERS, json=NEW_USER | change).status_code == 422


def test_update_is_saved_and_audited(admin, db):
    user = add_user(db, "dev@example.com", name="Dev")
    department = Department(name="Finance")
    db.add(department)
    db.commit()
    body = {
        "full_name": "Dev",
        "role": "manager",
        "department_id": department.id,
        "is_active": True,
    }
    response = admin.put(f"{USERS}/{user.id}", json=body)
    assert response.status_code == 200
    assert response.json()["role"] == "manager"
    assert last_audit(db).details == {
        "changes": {
            "role": ["employee", "manager"],
            "department_id": [None, department.id],
        }
    }


def test_deactivating_signs_the_user_out(admin, db):
    user = add_user(db, "dev@example.com", name="Dev")
    session = signed_in(user)
    assert session.get("/api/v1/auth/me").status_code == 200
    body = {
        "full_name": "Dev",
        "role": "employee",
        "department_id": None,
        "is_active": False,
    }
    assert admin.put(f"{USERS}/{user.id}", json=body).status_code == 200
    assert session.get("/api/v1/auth/me").status_code == 401


@pytest.mark.parametrize("change", [{"role": "employee"}, {"is_active": False}])
def test_admin_cannot_lock_themselves_out(admin, boss, change):
    body = {
        "full_name": "The Boss",
        "role": "admin",
        "department_id": None,
        "is_active": True,
    }
    response = admin.put(f"{USERS}/{boss.id}", json=body | change)
    assert response.status_code == 400


def test_password_reset_ends_old_logins(client, admin, db):
    user = add_user(db, "dev@example.com")
    session = signed_in(user)
    new = {"password": "a brand new password"}
    assert admin.post(f"{USERS}/{user.id}/password", json=new).status_code == 204
    assert session.get("/api/v1/auth/me").status_code == 401
    assert last_audit(db).action == "user.password_reset"
    assert last_audit(db).details == {}

    credentials = {"email": user.email, **new}
    assert client.post("/api/v1/auth/login", json=credentials).status_code == 200


def test_search_filters_and_pages(admin, db):
    for number in range(21):
        add_user(db, f"person{number}@example.com", name=f"Person {number:02}")
    add_user(db, "100%@example.com", Role.AGENT, "Odd One")

    def emails(**params):
        return [u["email"] for u in admin.get(USERS, params=params).json()["items"]]

    first = admin.get(USERS, params={"search": "PERSON"}).json()
    assert first["total"] == 21
    assert len(first["items"]) == first["page_size"] == 20
    assert emails(search="person", page=2) == ["person20@example.com"]
    assert emails(role="agent") == ["100%@example.com"]
    assert emails(search="%") == ["100%@example.com"]  # % is not a wildcard
    assert emails(active=False) == []


def test_unknown_user_is_not_found(admin):
    assert admin.get(f"{USERS}/999999").status_code == 404


def test_departments(admin, db):
    created = admin.post(DEPARTMENTS, json={"name": " Finance "})
    assert created.status_code == 201
    assert created.json()["name"] == "Finance"
    assert admin.post(DEPARTMENTS, json={"name": "finance"}).status_code == 409

    path = f"{DEPARTMENTS}/{created.json()['id']}"
    assert admin.put(path, json={"name": "Accounts"}).status_code == 200
    assert last_audit(db).details == {"changes": {"name": ["Finance", "Accounts"]}}
    assert [d["name"] for d in admin.get(DEPARTMENTS).json()] == ["Accounts"]
    assert admin.put(f"{DEPARTMENTS}/999999", json={"name": "X"}).status_code == 404


def test_audit_log(client, admin):
    admin.post(USERS, json=NEW_USER)
    admin.post(DEPARTMENTS, json={"name": "Finance"})
    credentials = {"email": NEW_USER["email"], "password": "wrong"}
    client.post("/api/v1/auth/login", json=credentials)

    everything = admin.get(AUDIT).json()
    assert everything["total"] == 3
    newest, _, oldest = everything["items"]
    assert (newest["action"], newest["actor_name"]) == ("login.failed", None)
    assert newest["target_name"] == "Meera Iyer"
    assert "key" not in newest["details"]
    assert (oldest["action"], oldest["actor_name"]) == ("user.created", "The Boss")

    for kind in ("logins", "users", "departments"):
        assert admin.get(AUDIT, params={"kind": kind}).json()["total"] == 1
    assert admin.get(AUDIT, params={"page": 2}).json()["items"] == []
