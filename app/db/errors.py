"""What a database error means, by its code: the messages depend on the language of the server."""
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.exceptions.customError import CustomError

UNIQUE = {"23505", "SQLITE_CONSTRAINT_UNIQUE", "SQLITE_CONSTRAINT_PRIMARYKEY"}
FOREIGN_KEY = {"23503", "SQLITE_CONSTRAINT_FOREIGNKEY"}
LOCKED = {"55P03"}
DEADLOCK = {"40P01"}


def error_code(error: DBAPIError):
    return getattr(error.orig, "pgcode", None) or getattr(error.orig, "sqlite_errorname", None)


def commit_unique(db, message: str):
    """Commits, and gives that message if someone else has just saved the same thing."""
    try:
        db.commit()
    except IntegrityError as e:
        if error_code(e) not in UNIQUE:
            raise
        raise CustomError(409, message) from e
