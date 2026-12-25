from sqlalchemy import URL, create_engine
from sqlalchemy.orm import Session

from app.core.config import settings

url = URL.create(
    "postgresql+psycopg",
    username=settings.postgres_user,
    password=settings.postgres_password,
    host=settings.db_host,
    port=settings.db_port,
    database=settings.postgres_db,
)
engine = create_engine(url, pool_pre_ping=True, connect_args={"connect_timeout": 3})


def get_db():
    """Give each request its own session. Unsaved changes are rolled back."""
    with Session(engine) as session:
        yield session
