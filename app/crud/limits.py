"""
How much a company can have. They are far above any real restaurant: they only keep one customer from
making the server slow for the others. They are not a commercial limit.
"""
from fastapi import status
from sqlalchemy.orm import Session

from app.exceptions.customError import CustomError

MAX_BRANCHES, MAX_AREAS, MAX_ROLES, MAX_EMPLOYEES, MAX_MANAGERS = 100, 30, 30, 200, 200
MAX_MESSAGES, MESSAGE_LENGTH = 40, 1000  # to the assistant, in the guide of a branch


def check_room(db: Session, model, condition, limit: int):
    if db.query(model.id).filter(condition).count() >= limit:
        raise CustomError(status.HTTP_409_CONFLICT, f"There cannot be more than {limit}. Contact support if you need more")
