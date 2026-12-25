import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

# Set before the app is imported. These override .env while testing.
os.environ["JWT_SECRET"] = "for-automated-tests-only-not-a-real-secret"
os.environ["COOKIE_SECURE"] = "false"

from app.database.session import get_db, url  # noqa: E402
from app.main import app  # noqa: E402

TEST_DB = "itsm_test"


@pytest.fixture(scope="session")
def alembic_config():
    return Config(Path(__file__).parents[1] / "alembic.ini")


@pytest.fixture(scope="session")
def test_engine(alembic_config):
    """Builds a separate database, so tests never touch your real data."""
    assert url.database != TEST_DB, "POSTGRES_DB must not be the test database"
    admin = create_engine(url, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)"))
        connection.execute(text(f"CREATE DATABASE {TEST_DB}"))
    admin.dispose()

    engine = create_engine(url.set(database=TEST_DB))
    with engine.begin() as connection:
        alembic_config.attributes["connection"] = connection
        # Up, down, up again proves that the migration can also be undone.
        command.upgrade(alembic_config, "head")
        command.downgrade(alembic_config, "base")
        command.upgrade(alembic_config, "head")
    yield engine
    engine.dispose()


@pytest.fixture
def db(test_engine):
    """A session whose changes are undone after each test."""
    with test_engine.connect() as connection:
        transaction = connection.begin()
        with Session(connection, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()


@pytest.fixture
def client(db):
    """Calls the API without a running server, using the test database."""
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()
