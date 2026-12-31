"""Many days of many people at once: all of them are saved, or none is."""
from collections import defaultdict

from fastapi import status
from sqlalchemy import null
from sqlalchemy.orm import Session

from app.auth.scope import get_visible, lock_branch, not_found, visible
from app.crud.audit import record
from app.crud.cover import close_of
from app.crud.missed import note_missed, set_reason
from app.db.errors import commit_unique
from app.exceptions.customError import CustomError
from app.models import Account, Branch, Employee, Lock, Shift, TimeOffRequest
from app.models.lock_reason import LockReason
from app.models.request import APPROVED
from app.schemas.absence import AbsencesUpdate

CHANGED = "Someone else has just changed this. Reload and try again"


def _approved_requests(db: Session, account: Account, days):
    """
    The approved requests of those people that touch those days. Nobody withdraws them until this ends. An absence
    only comes from a request of that person which is still approved and has that day.
    """
    dates = [day.date for day in days]
    requests = visible(db, account, TimeOffRequest).filter(
        TimeOffRequest.employee_id.in_({day.employee_id for day in days}), TimeOffRequest.status == APPROVED,
        TimeOffRequest.first_date <= max(dates), TimeOffRequest.last_date >= min(dates),
    )
    approved = {request.id: request for request in requests.order_by(TimeOffRequest.id).with_for_update(of=TimeOffRequest)}
    for day in days:
        if day.absence and day.absence.request_id:
            request = approved.get(day.absence.request_id)
            if not request or request.employee_id != day.employee_id or not request.first_date <= day.date <= request.last_date:
                raise CustomError(status.HTTP_409_CONFLICT, CHANGED)
    return approved

def set_absences(db: Session, account: Account, branch_id: int, update: AbsencesUpdate):
    """
    Leaves each day as it is sent. If there is an absence or a shift there that whoever sends it had not seen,
    nothing changes. The shifts are never touched. Returns what to send to leave everything as it was.
    """
    get_visible(db, account, Branch, branch_id)
    lock_branch(db, branch_id)
    ids, dates = {day.employee_id for day in update.days}, [day.date for day in update.days]
    # Always in the same order. A shift that is being saved for one of them waits, or this does.
    employees = visible(db, account, Employee).filter(Employee.id.in_(ids), Employee.branch_id == branch_id).order_by(Employee.id).with_for_update(of=Employee, key_share=True).all()
    if len(employees) != len(ids):
        raise not_found(Employee)

    # Those that wait for an answer before the days, as whoever ends one of them does
    approved = _approved_requests(db, account, update.days)
    freed = defaultdict(list)
    for day in update.days:
        if day.seen and not day.absence:
            freed[day.employee_id].append(day.date)
    for employee_id in sorted(freed):
        close_of(db, account, employee_id, freed[employee_id])

    inside = lambda model, day: db.query(model).filter(model.employee_id.in_(ids), day.between(min(dates), max(dates))).order_by(model.id).populate_existing()
    locks = {(lock.employee_id, lock.locked_date): lock for lock in inside(Lock, Lock.locked_date).with_for_update()}
    shifts = defaultdict(set)
    for shift in inside(Shift, Shift.date):
        shifts[shift.employee_id, shift.date].add(shift.id)
    seen_shifts, undo_shifts = set(update.seen_shifts), []
    for day in update.days:
        lock, there = locks.get((day.employee_id, day.date)), shifts[day.employee_id, day.date]
        if (lock and lock.id) != day.seen or (day.absence and there - seen_shifts):
            raise CustomError(status.HTTP_409_CONFLICT, CHANGED)
        if lock:
            undo_shifts += sorted(there)

    before, made = {}, {}
    for day in update.days:
        if lock := locks.get((day.employee_id, day.date)):
            before[day.employee_id, day.date] = {"lock_reason": lock.lock_reason, "note": lock.note, "request_id": lock.request_id, "missed_minutes": lock.missed_minutes, "reason_before": lock.reason_before}
            db.delete(lock)
    db.flush()  # a new absence never has the number of the one that was seen
    for day in update.days:
        if day.absence:
            new, old = day.absence, before.get((day.employee_id, day.date))
            lock = Lock(employee_id=day.employee_id, locked_date=day.date)
            if old and "missed_minutes" not in new.model_fields_set:
                lock.lock_reason, lock.missed_minutes, lock.reason_before = old["lock_reason"], old["missed_minutes"], old["reason_before"]
                set_reason(lock, new.lock_reason)
            else:  # to put it back as it was, or a new one
                lock.missed_minutes, lock.reason_before = new.missed_minutes, new.reason_before
            lock.note, lock.request_id = new.note, new.request_id
            if old and "request_id" not in new.model_fields_set and old["request_id"] in approved and new.lock_reason in (LockReason.SICK, old["lock_reason"], old["reason_before"]):
                lock.request_id = old["request_id"]  # if that request is withdrawn, the day is still one of its days
            lock.lock_reason = new.lock_reason or null()  # some old ones have none, and a plain None would be given the default
            made[day.employee_id, day.date] = lock
    note_missed(db, account, made.values())
    db.add_all(made.values())

    actions = defaultdict(list)
    for key in sorted(before.keys() | made.keys()):
        action = "updated" if key in before and key in made else "created" if key in made else "deleted"
        actions[action, key[0]].append(key[1])
    for (action, employee_id), changed in actions.items():
        record(db, account, f"absence.{action}", employee_id, dates=[day.isoformat() for day in changed])
    commit_unique(db, CHANGED)
    return {"undo": {
        "days": [{"employee_id": day.employee_id, "date": day.date, "seen": day.absence and made[day.employee_id, day.date].id, "absence": before.get((day.employee_id, day.date))} for day in update.days],
        "seen_shifts": undo_shifts,
    }}
