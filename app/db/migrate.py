"""
Brings the database up to date: python -m app.db.migrate

- An empty database gets every table.
- One made before there were migrations is first compared with the baseline revision. If it is
  not exactly the same nothing is changed, because the next revisions could damage it.
- One that already has a version only gets the revisions it lacks.

Everything is a single transaction, and a second process waits until the first one finishes.
"""
import os
import sys

from alembic import command
from alembic.config import Config
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from alembic.util import CommandError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.config import ROOT
from app.db.db import engine

BASELINE = "0001"
LOCK_KEY = 7_406_120_001  # any number, always the same

DESCRIBE = """
    WITH own AS (SELECT oid FROM pg_class WHERE relnamespace = CAST(:schema AS regnamespace) 
                 AND relkind IN ('r', 'p', 'v', 'm', 'f') AND relname <> 'alembic_version')
    SELECT format('table %s: column %s %s%s%s', attrelid::regclass, attname, format_type(atttypid, atttypmod),
                  CASE WHEN attnotnull THEN ' not null' END, ' default ' || pg_get_expr(adbin, adrelid))
      FROM pg_attribute LEFT JOIN pg_attrdef ON adrelid = attrelid AND adnum = attnum
     WHERE attrelid IN (SELECT oid FROM own) AND attnum > 0 AND NOT attisdropped
    UNION ALL
    SELECT format('table %s: constraint %s %s', conrelid::regclass, conname, pg_get_constraintdef(oid))
      FROM pg_constraint WHERE conrelid IN (SELECT oid FROM own) AND contype <> 'n'
    UNION ALL
    SELECT format('table %s: %s', indrelid::regclass, replace(pg_get_indexdef(indexrelid), format(' ON %s.', CAST(:schema AS regnamespace)), ' ON '))
      FROM pg_index WHERE indrelid IN (SELECT oid FROM own)
    UNION ALL
    SELECT format('table %s: trigger %s', tgrelid::regclass, tgname) FROM pg_trigger WHERE tgrelid IN (SELECT oid FROM own) AND NOT tgisinternal
    UNION ALL
    SELECT format('type %s: %s', enumtypid::regtype, string_agg(enumlabel, ', ' ORDER BY enumsortorder))
      FROM pg_enum JOIN pg_type ON pg_type.oid = enumtypid WHERE typnamespace = CAST(:schema AS regnamespace) GROUP BY enumtypid
"""


class MigrationError(Exception):
    pass


def migrate(connection):
    """Inside the caller's transaction, which must be undone if there is an error."""
    config = Config(ROOT / "alembic.ini")
    config.attributes["connection"] = connection

    connection.execute(text("SET LOCAL lock_timeout = '60s'"))
    connection.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": LOCK_KEY})

    current = set(MigrationContext.configure(connection).get_current_heads())
    unknown = current - {revision.revision for revision in ScriptDirectory.from_config(config).walk_revisions()}
    if unknown and os.environ.get("ALLOW_NEWER_SCHEMA", "").lower() == "true":
        # Going back to the previous version after a failed update. Migrations only add, so it can use the tables.
        print("The database is of a newer version. It stays as it is")
        return
    if unknown:
        raise MigrationError("It was made by a newer version of the application. Use that one, or see how to go back in docs/DEPLOYMENT.md")
    if not current:
        schema = connection.execute(text("SELECT current_schema()")).scalar()
        found = _describe(connection, schema)
        if found:
            _check_is_baseline(connection, config, found)
            command.stamp(config, BASELINE)
    command.upgrade(config, "head")


def _describe(connection, schema: str) -> set:
    # With only that schema in the path the names come without it, so two schemas can be compared.
    with connection.begin_nested() as savepoint:
        connection.execute(text("SELECT set_config('search_path', quote_ident(:schema), true)"), {"schema": schema})
        lines = set(connection.execute(text(DESCRIBE), {"schema": schema}).scalars())
        savepoint.rollback()
    return lines


def _check_is_baseline(connection, config, found: set):
    """Creates the baseline in a schema of its own, only to compare it, and undoes it."""
    with connection.begin_nested() as savepoint:
        connection.execute(text("CREATE SCHEMA gastro_baseline"))
        connection.execute(text("SET LOCAL search_path = gastro_baseline"))
        with Operations.context(MigrationContext.configure(connection)):
            ScriptDirectory.from_config(config).get_revision(BASELINE).module.upgrade()
        expected = _describe(connection, "gastro_baseline")
        savepoint.rollback()

    if found != expected:
        differences = [f"  missing: {line}" for line in sorted(expected - found)] + [f"  unexpected: {line}" for line in sorted(found - expected)]
        raise MigrationError("The tables are not those of the last version without migrations. Nothing was changed. Differences:\n" + "\n".join(differences))


def main() -> int:
    if engine.dialect.name != "postgresql":
        print("Migrations need PostgreSQL", file=sys.stderr)
        return 1
    try:
        with engine.begin() as connection:
            migrate(connection)
    except (MigrationError, CommandError, RuntimeError) as e:
        print(f"The database was not migrated. {e}", file=sys.stderr)
        return 1
    except SQLAlchemyError as e:
        print(f"The database was not migrated, nothing was changed. {getattr(e, 'orig', None) or e}", file=sys.stderr)
        return 1
    print("The database is up to date")
    return 0


if __name__ == "__main__":
    sys.exit(main())
