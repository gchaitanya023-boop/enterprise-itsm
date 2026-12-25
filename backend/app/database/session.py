from sqlalchemy import URL, create_engine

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
