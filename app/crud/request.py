from datetime import timedelta

from fastapi import status
from sqlalchemy.orm import Session, joinedload

from app.auth.scope import get_visible, lock_branch, lock_row, visible
from app.crud.audit import record
from app.crud.notification import notify
from app.db.errors import commit_unique
from app.exceptions.customError import CustomError
from app.models import Account, Branch, Lock, Shift, TimeOffRequest
from app.models.lock_reason import LockReason
from app.models.request import APPROVED, CANCELLED, PENDING, REJECTED
from app.schemas.request import RequestCreate
from app.utils.clock import today, utcnow

MAX_DAYS = 60
MAX_PENDING = 20
REASONS = {"vacation": LockReason.VACATION, "unavailable": LockReason.WISH}


def get_branch_requests(db: Session, account: Account, branch_id: int, wanted: str | None, skip: int, limit: int):
    get_visible(db, account, Branch, branch_id)
    query = visible(db, account, TimeOffRequest).filter(Branch.id == branch_id).options(joinedload(TimeOffRequest.employee))
    if wanted:
        query = query.filter(TimeOffRequest.status == wanted)
    return query.order_by(TimeOffRequest.id.desc()).offset(skip).limit(limit).all()

def _get_locked(db: Session, account: Account, request_id: int):
    request = get_visible(db, account, TimeOffRequest, request_id)
    lock_branch(db, request.employee.branch_id)
    return lock_row(db, request)

def _decide(db: Session, account: Account, request: TimeOffRequest, decision: str, answer: str | None):
    request.status, request.answer = decision, answer
    request.decided_at, request.decided_by_id = utcnow(), account.id
    record(db, account, f"request.{decision}", request.employee_id, request_id=request.id)

def approve(db: Session, account: Account, request_id: int, answer: str | None):
    """Blocks the days. The shifts that person already has on them stay: they are returned, to be changed by hand."""
    request = _get_locked(db, account, request_id)
    if request.status != PENDING:
        raise CustomError(status.HTTP_409_CONFLICT, "The request was already answered")

    _decide(db, account, request, APPROVED, answer)
    taken = {lock.locked_date for lock in db.query(Lock).filter(Lock.employee_id == request.employee_id, Lock.locked_date.between(request.first_date, request.last_date))}
    for number in range((request.last_date - request.first_date).days + 1):
        day = request.first_date + timedelta(days=number)
        if day not in taken:
            db.add(Lock(employee_id=request.employee_id, locked_date=day, lock_reason=REASONS[request.kind], request_id=request.id))
    notify(db, "request_approved", {request.employee_id: _dates(request)})
    shifts = db.query(Shift).filter(Shift.employee_id == request.employee_id, Shift.date.between(request.first_date, request.last_date)).order_by(Shift.date).all()
    commit_unique(db, "There is already a block for that employee on that date")
    return {"request": request, "shifts": shifts}

def reject(db: Session, account: Account, request_id: int, answer: str | None, seen: str | None = None):
    """Also withdraws an approval: the days it blocked are free again."""
    request = _get_locked(db, account, request_id)
    if request.status not in (PENDING, APPROVED) or (seen and seen != request.status):
        raise CustomError(status.HTTP_409_CONFLICT, "The request was already answered")
    for lock in db.query(Lock).filter(Lock.request_id == request.id).order_by(Lock.id).with_for_update():
        if lock.missed_minutes is None and lock.lock_reason is not LockReason.SICK:
            db.delete(lock)
        else:  # since then they fell ill, or did not come: that is still true
            lock.request_id = lock.reason_before = None
            if lock.lock_reason is not LockReason.SICK:
                lock.lock_reason = None
    _decide(db, account, request, REJECTED, answer)
    notify(db, "request_rejected", {request.employee_id: _dates(request)})
    db.commit()
    return {"request": request, "shifts": []}

def _dates(request: TimeOffRequest):
    return {"first": request.first_date.isoformat(), "last": request.last_date.isoformat()}


# What an employee does with their own requests. Nothing here takes the id of an employee.

def _own(db: Session, account: Account):
    return db.query(TimeOffRequest).filter(TimeOffRequest.employee_id == account.employee_id)

def get_own_requests(db: Session, account: Account, skip: int, limit: int):
    return _own(db, account).order_by(TimeOffRequest.id.desc()).offset(skip).limit(limit).all()

def create_request(db: Session, account: Account, data: RequestCreate):
    lock_row(db, account.employee)  # two at once would not see each other
    if data.last_date < data.first_date:
        raise CustomError(status.HTTP_422_UNPROCESSABLE_CONTENT, "The end of the range must not be before its start")
    if data.first_date < today(account.company):
        raise CustomError(status.HTTP_422_UNPROCESSABLE_CONTENT, "The request must be for days that have not passed")
    if (data.last_date - data.first_date).days >= MAX_DAYS:
        raise CustomError(status.HTTP_422_UNPROCESSABLE_CONTENT, f"The range cannot be longer than {MAX_DAYS} days")
    waiting = _own(db, account).filter(TimeOffRequest.status.in_((PENDING, APPROVED)))
    if waiting.filter(TimeOffRequest.first_date <= data.last_date, TimeOffRequest.last_date >= data.first_date).first():
        raise CustomError(status.HTTP_409_CONFLICT, "There is already a request for some of those days")
    if _own(db, account).filter(TimeOffRequest.status == PENDING).count() >= MAX_PENDING:
        raise CustomError(status.HTTP_409_CONFLICT, "There are too many requests without an answer")

    request = TimeOffRequest(employee_id=account.employee_id, status=PENDING, **data.model_dump())
    db.add(request)
    db.flush()
    record(db, account, "request.created", account.employee_id, request_id=request.id)
    db.commit()
    return request

def cancel_request(db: Session, account: Account, request_id: int):
    request = _own(db, account).filter(TimeOffRequest.id == request_id).with_for_update().first()
    if not request:
        raise CustomError(status.HTTP_404_NOT_FOUND, "Request not found")
    if request.status != PENDING:
        raise CustomError(status.HTTP_409_CONFLICT, "The request was already answered")
    request.status = CANCELLED
    record(db, account, "request.cancelled", account.employee_id, request_id=request.id)
    db.commit()
    return request
