from alembic import context

import app.models  # noqa: F401  (registers every table)
from app.database.base import Base
from app.database.session import engine


def migrate(connection):
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


# Tests supply a connection to their own database.
# On the command line there is none, so the database from .env is used.
supplied = context.config.attributes.get("connection")
if supplied is not None:
    migrate(supplied)
else:
    with engine.connect() as connection:
        migrate(connection)
    print("Database is ready:", engine.url.database)
