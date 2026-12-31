from datetime import date

from fastapi import status
from sqlalchemy.orm import Session

from app.auth.scope import get_visible, lock_branch, lock_row, visible
from app.crud.audit import record
from app.crud.cover import close_of
from app.crud.missed import note_missed, set_reason
from app.db.errors import commit_unique
from app.exceptions.customError import CustomError
from app.models import Account, Employee, Lock
from app.models.lock_reason import LockReason
from app.schemas.lock import LockCreate, LockUpdate

REPEATED = "There is already a block for that employee on that date"


def get_lock(db: Session, account: Account, lock_id: int):
    return get_visible(db, account, Lock, lock_id)

def get_all_locks(db: Session, account: Account, skip: int, limit: int):
    return visible(db, account, Lock).order_by(Lock.id).offset(skip).limit(limit).all()

def _check_not_repeated(db: Session, employee_id: int, day: date, lock_id: int | None = None):
    if db.query(Lock).filter(Lock.employee_id == employee_id, Lock.locked_date == day, Lock.id != lock_id).first():
        raise CustomError(status_code=status.HTTP_409_CONFLICT, detail=REPEATED)

def create_lock(db: Session, account: Account, lock: LockCreate):
    employee = get_visible(db, account, Employee, lock.employee_id)
    lock_branch(db, employee.branch_id)
    _check_not_repeated(db, lock.employee_id, lock.locked_date)

    created_lock = Lock(locked_date=lock.locked_date, note=lock.note, lock_reason=lock.lock_reason or LockReason.WISH, employee_id=lock.employee_id)
    note_missed(db, account, [created_lock])
    db.add(created_lock)
    record(db, account, "absence.created", lock.employee_id, date=lock.locked_date.isoformat())
    commit_unique(db, REPEATED)
    return created_lock

def update_lock(db: Session, account: Account, lock_id: int, lock: LockUpdate):
    searched_lock = get_lock(db, account, lock_id)
    lock_branch(db, searched_lock.employee.branch_id)

    # Only the note can be cleared with null
    update_data = {key: value for key, value in lock.model_dump(exclude_unset=True).items() if value is not None or key == "note"}
    if "locked_date" in update_data:
        _check_not_repeated(db, searched_lock.employee_id, update_data["locked_date"], lock_id)

    is_moved = "locked_date" in update_data and update_data["locked_date"] != searched_lock.locked_date
    if is_moved:
        close_of(db, account, searched_lock.employee_id, [searched_lock.locked_date])
    searched_lock = lock_row(db, searched_lock)
    if "lock_reason" in update_data:
        set_reason(searched_lock, update_data.pop("lock_reason"))
    for key, value in update_data.items():
        setattr(searched_lock, key, value)
    if is_moved:
        searched_lock.missed_minutes = searched_lock.reason_before = None  # those were of the other day
    note_missed(db, account, [searched_lock])
    record(db, account, "absence.updated", searched_lock.employee_id, date=searched_lock.locked_date.isoformat())  # not what: that the reason changed already says something of their health
    commit_unique(db, REPEATED)
    return searched_lock

def delete_lock(db: Session, account: Account, lock_id: int):
    searched_lock = get_lock(db, account, lock_id)
    lock_branch(db, searched_lock.employee.branch_id)

    close_of(db, account, searched_lock.employee_id, [searched_lock.locked_date])
    db.delete(searched_lock)
    record(db, account, "absence.deleted", searched_lock.employee_id, date=searched_lock.locked_date.isoformat())
    db.commit()
    return searched_lock
