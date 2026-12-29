from alembic import context

from app import models  # noqa: F401  (registers every table)
from app.db.db import Base, engine


def run(connection):
    context.configure(connection=connection, target_metadata=Base.metadata, compare_type=True, compare_server_default=True)
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    raise SystemExit("Only online migrations are supported")

# app/db/migrate.py gives its own connection, so that everything is a single transaction.
connection = context.config.attributes.get("connection")
if connection is not None:
    run(connection)
else:
    with engine.connect() as connection:
        run(connection)
