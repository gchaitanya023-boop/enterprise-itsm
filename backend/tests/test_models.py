import pytest
from alembic import command
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.models import AuditLog, Department, Role, User


def new_user(**changes):
    values = {
        "email": "ravi@example.com",
        "full_name": "Ravi Kumar",
        "password_hash": "not-a-real-hash",
        "role": Role.EMPLOYEE,
    }
    return User(**{**values, **changes})


def save(db, record):
    db.add(record)
    db.flush()
    return record


def test_migration_matches_models(test_engine, alembic_config):
    with test_engine.connect() as connection:
        alembic_config.attributes["connection"] = connection
        command.check(alembic_config)


def test_new_user_is_active_and_has_a_department(db):
    department = save(db, Department(name="Finance"))
    user = save(db, new_user(department_id=department.id))
    db.refresh(user)
    assert user.is_active is True
    assert user.department_id == department.id
    assert user.created_at is not None


def test_duplicate_email_is_rejected(db):
    save(db, new_user())
    with pytest.raises(IntegrityError, match="uq_users_email"):
        save(db, new_user(full_name="Someone Else"))


def test_unknown_role_is_rejected(db):
    with pytest.raises(IntegrityError, match="ck_users_role"):
        save(db, new_user(role="superhero"))


def test_uppercase_email_is_rejected(db):
    with pytest.raises(IntegrityError, match="ck_users_email_lowercase"):
        save(db, new_user(email="Ravi@Example.com"))


def test_user_with_history_cannot_be_deleted(db):
    user = save(db, new_user())
    save(db, AuditLog(actor_id=user.id, action="login", entity_type="user"))
    with pytest.raises(IntegrityError, match="fk_audit_logs_actor_id"):
        db.execute(text("DELETE FROM users"))


@pytest.mark.parametrize(
    "sql", ["UPDATE audit_logs SET action = 'x'", "DELETE FROM audit_logs"]
)
def test_audit_history_cannot_be_changed(db, sql):
    save(db, AuditLog(action="login", entity_type="user"))
    with pytest.raises(DBAPIError, match="append-only"):
        db.execute(text(sql))
