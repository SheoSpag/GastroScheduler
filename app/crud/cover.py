"""
Somebody does not come, and whoever could work instead is asked, all at once. They say yes or no, a manager
chooses, and the shift becomes theirs: in the working copy, and in what is published. Whoever was going to work
keeps those hours as missed (Lock.missed_minutes), which is what an illness needs.

A request only makes sense while the shift is as it was. If somebody moves it, gives it to another person or
deletes it, the request is over at once for everybody (`_is_live`), and the worker closes it later.
"""
from datetime import datetime, timedelta

from fastapi import status
from sqlalchemy import null
from sqlalchemy.orm import Session, joinedload, selectinload

from app.auth.scope import get_visible, lock_branch, lock_row, not_found, visible
from app.crud.audit import record
from app.crud.missed import told_minutes
from app.crud.notification import notify, tell
from app.crud.shift import check_version, find_problems, in_audit, openings_of, validate_shift
from app.db.errors import commit_unique
from app.exceptions.customError import CustomError
from app.models import Account, Branch, CoverAnswer, CoverRequest, DaySettings, Employee, Lock, PublishedShift, ScheduleVersion, Shift
from app.models.account import OWNER
from app.models.cover import CANCELLED, FILLED, NO, OPEN, YES
from app.models.lock_reason import LockReason
from app.utils.clock import elapsed_minutes, now as local_now, today, utcnow
from app.utils.shift_rules import break_minutes, weekly_minutes

DAYS_SEEN = 7  # how long a finished one is still shown
CHANGED = "Someone else has just changed this. Reload and try again"
OVER = "This shift no longer needs to be covered"


def _minutes(start: datetime, end: datetime) -> int:
    return round((end - start).total_seconds() / 60)

def _is_live(request: CoverRequest, moment: datetime) -> bool:
    """The shift is still there, still of who is missing, at the same time, and has not ended."""
    shift = request.shift
    return bool(
        request.status == OPEN and shift and shift.employee_id == request.absent_id
        and (shift.start_date_time, shift.end_date_time) == (request.start_date_time, request.end_date_time) and request.end_date_time > moment
    )

def _data(request: CoverRequest):
    """What whoever is asked gets. Never who is missing, nor why."""
    return {
        "cover_id": request.id, "start": request.start_date_time.isoformat(), "end": request.end_date_time.isoformat(),
        "area": request.area_name, "role": request.role_name,
    }

def _describe(request: CoverRequest, moment: datetime):
    return {
        "id": request.id, "status": request.status if request.status != OPEN or _is_live(request, moment) else CANCELLED,
        "date": request.date, "start_date_time": request.start_date_time, "end_date_time": request.end_date_time,
        "area_name": request.area_name, "role_name": request.role_name, "created_at": request.created_at, "shift_id": request.shift_id,
        "absent_id": request.absent_id, "absent_name": request.absent and request.absent.name,
        "covered_by_id": request.covered_by_id, "covered_by_name": request.covered_by and request.covered_by.name,
        "answers": [
            {"employee_id": item.employee_id, "name": item.employee.name, "answer": item.answer, "answered_at": item.answered_at, "was_told": item.employee.access == "active"}
            for item in request.answers
        ],
    }

def _loaded(query):
    return query.options(
        joinedload(CoverRequest.shift), joinedload(CoverRequest.absent), joinedload(CoverRequest.covered_by),
        selectinload(CoverRequest.answers).joinedload(CoverAnswer.employee).joinedload(Employee.account),
    )


def _close(db: Session, request: CoverRequest, result: str, told=frozenset()):
    """Tells those who had not said no that they need not come. `told` already know something else."""
    request.status, request.closed_at = result, utcnow()
    waiting = [item.employee_id for item in request.answers if item.answer != NO and item.employee_id not in told]
    if request.end_date_time > local_now(request.branch.company):
        notify(db, "cover_closed", {employee_id: _data(request) for employee_id in waiting})

def close_stale(db: Session, branch_ids=None):
    """Those whose shift changed or ended. The worker calls it, and whoever is going to open another one."""
    query = db.query(CoverRequest).filter(CoverRequest.status == OPEN)
    if branch_ids is not None:
        query = query.filter(CoverRequest.branch_id.in_(branch_ids))
    for request in query.order_by(CoverRequest.id).with_for_update(skip_locked=True, of=CoverRequest).all():
        if not _is_live(request, local_now(request.branch.company)):
            _close(db, request, CANCELLED)

def close_of(db: Session, account: Account, employee_id: int, dates):
    """Whoever was missing on those days is not any more: nobody has to cover them."""
    for request in db.query(CoverRequest).filter(CoverRequest.status == OPEN, CoverRequest.absent_id == employee_id, CoverRequest.date.in_(dates)).order_by(CoverRequest.id).with_for_update(of=CoverRequest).all():
        _close(db, request, CANCELLED)
        record(db, account, "cover.cancelled", request.id, shift_id=request.shift_id)


# What a manager does

def _week_minutes(db: Session, account: Account, employees, week_start):
    """What each one works that week, as it counts for their contract."""
    found = {employee.id: 0 for employee in employees}
    minors = {employee.id for employee in employees if employee.is_minor}
    rows = db.query(Shift.employee_id, Shift.start_date_time, Shift.end_date_time).filter(Shift.employee_id.in_(found), Shift.date >= week_start, Shift.date < week_start + timedelta(days=7))
    for employee_id, start, end in rows:
        found[employee_id] += _counted(account, _minutes(start, end), employee_id in minors)
    return found

def _counted(account: Account, minutes: int, is_minor: bool) -> int:
    return minutes - (0 if account.company.breaks_paid else break_minutes(minutes, is_minor))

def get_cover(db: Session, account: Account, shift_id: int):
    """Who could work that shift. Minors are left to a person: they can still be given it by hand."""
    shift = get_visible(db, account, Shift, shift_id)
    branch, role, day = shift.role.area.branch, shift.role, shift.date
    team = db.query(Employee).filter(Employee.branch_id == branch.id, Employee.is_active, Employee.id != shift.employee_id).options(
        selectinload(Employee.roles), joinedload(Employee.account),
    ).order_by(Employee.name, Employee.id).all()
    ids = [employee.id for employee in team]
    openings = openings_of(role.area, {item.week_day: item for item in db.query(DaySettings).filter(DaySettings.branch_id == branch.id)}, day)
    blocked = {employee_id for employee_id, in db.query(Lock.employee_id).filter(Lock.employee_id.in_(ids), Lock.locked_date == day)}
    near = db.query(Shift).filter(Shift.employee_id.in_(ids), Shift.date >= day - timedelta(days=1), Shift.date <= day + timedelta(days=1)).all()
    week_start = day - timedelta(days=day.weekday())
    worked, rules = _week_minutes(db, account, team, week_start), account.company.rules
    days = db.query(Shift.employee_id, Shift.date).filter(Shift.employee_id.in_(ids), Shift.date >= week_start, Shift.date < week_start + timedelta(days=7)).distinct().all()

    candidates, others = [], []
    for employee in team:
        who = {"employee_id": employee.id, "name": employee.name}
        if role not in employee.roles:
            continue  # it would be a list of the whole team
        if employee.is_minor:
            others.append({**who, "detail": "They are under 18"})
            continue
        problems = find_problems(employee, role, shift.start_date_time, shift.end_date_time, openings, employee.id in blocked, [item for item in near if item.employee_id == employee.id], rules)
        # That the shift itself breaks a rule is not a problem of whoever covers it, but it cannot be given to them either.
        if problem := next(problems, None):
            others.append({**who, "detail": problem[1]})
            continue
        minutes = worked[employee.id] + _counted(account, _minutes(shift.start_date_time, shift.end_date_time), False)
        warning = None
        if minutes > rules.max_week_minutes:
            warning = "The employee exceeds the weekly limit of hours"
        elif sum(employee_id == employee.id for employee_id, _ in days) >= rules.max_days_per_week:
            warning = "The employee works too many days in the week"
        elif minutes > weekly_minutes(employee.monthly_hours):
            warning = "The employee works more than their contract"
        candidates.append({
            **who, "can_be_told": employee.access == "active", "week_hours": round(minutes / 60, 1),
            "contracted_hours": round(weekly_minutes(employee.monthly_hours) / 60, 1), "warning": warning,
        })
    moment, noted = local_now(account.company), _noted(db, shift.employee_id, day)
    current = _loaded(db.query(CoverRequest)).filter(CoverRequest.shift_id == shift.id, CoverRequest.status == OPEN).first()
    return {
        "shift": {
            "id": shift.id, "version": shift.version, "date": day, "start_date_time": shift.start_date_time, "end_date_time": shift.end_date_time,
            "area_name": role.area.name, "role_name": role.name or "", "employee_name": shift.employee.name,
        },
        "is_published": _published(db, branch.id, week_start) is not None,
        "noted": noted and ("sick" if noted.lock_reason is LockReason.SICK else "other"),
        "request": _describe(current, moment) if current and _is_live(current, moment) else None,
        # First those it costs nothing to ask
        "candidates": sorted(candidates, key=lambda item: (item["warning"] is not None, not item["can_be_told"])), "others": others,
    }

def _published(db: Session, branch_id: int, week_start):
    return db.query(ScheduleVersion).filter(ScheduleVersion.branch_id == branch_id, ScheduleVersion.week_start == week_start, ScheduleVersion.is_current).first()

def ask_for_cover(db: Session, account: Account, shift_id: int, version: int, is_sick: bool, employee_ids):
    """
    Also blocks the day of who is missing: whatever happens with the shift, they are not there. Without anybody
    to ask, it does only that, and returns None.
    """
    shift = get_visible(db, account, Shift, shift_id)
    branch_id = shift.role.area.branch_id
    lock_branch(db, branch_id)
    lock_row(db, shift)
    check_version(shift, version)
    moment = local_now(account.company)
    if shift.end_date_time <= moment:
        raise CustomError(status.HTTP_409_CONFLICT, "That shift has already ended")
    if not _published(db, branch_id, shift.date - timedelta(days=shift.date.weekday())):
        raise CustomError(status.HTTP_409_CONFLICT, "Publish the week first: nobody knows about this shift yet")
    close_stale(db, [branch_id])
    db.flush()
    asked = db.query(Employee).filter(Employee.id.in_(employee_ids), Employee.branch_id == branch_id, Employee.is_active, Employee.id != shift.employee_id).order_by(Employee.id).all()
    if len(asked) != len(set(employee_ids)):
        raise not_found(Employee)
    if any(employee.is_minor for employee in asked):
        raise CustomError(status.HTTP_409_CONFLICT, "They are under 18")

    absent = lock_row(db, shift.employee)
    lock = db.query(Lock).filter(Lock.employee_id == absent.id, Lock.locked_date == shift.date).with_for_update().first()
    if not lock:
        lock = Lock(employee_id=absent.id, locked_date=shift.date, lock_reason=LockReason.SICK if is_sick else null())  # they did not ask for that day
        db.add(lock)
        record(db, account, "absence.created", absent.id, date=shift.date.isoformat())
    else:
        if lock.missed_minutes is None and lock.lock_reason != LockReason.SICK:
            lock.reason_before = lock.lock_reason or LockReason.WISH  # to leave it as it was if they come after all
        if is_sick:
            lock.lock_reason = LockReason.SICK
        record(db, account, "absence.updated", absent.id, date=shift.date.isoformat())  # always: only when they are ill would say that they are
    if lock.missed_minutes is None:
        told = told_minutes(db, account, [lock]).get((absent.id, shift.date))
        lock.missed_minutes = told or _counted(account, elapsed_minutes(account.company, shift.start_date_time, shift.end_date_time), absent.is_minor)
    if not asked:
        commit_unique(db, CHANGED)
        return None

    request = CoverRequest(
        shift=shift, branch_id=branch_id, created_by_id=account.id, absent=absent, date=shift.date, start_date_time=shift.start_date_time, end_date_time=shift.end_date_time,
        area_name=shift.role.area.name, role_name=shift.role.name or "", answers=[CoverAnswer(employee=employee) for employee in asked],
    )
    db.add(request)
    db.flush()
    told = notify(db, "cover_asked", {employee.id: _data(request) for employee in asked})
    record(db, account, "cover.asked", request.id, shift_id=shift.id, asked=len(asked), told=told)
    commit_unique(db, CHANGED)
    return _describe(request, moment)

def get_covers(db: Session, account: Account, branch_id: int):
    """The open ones, and what happened with the last ones."""
    get_visible(db, account, Branch, branch_id)
    query = visible(db, account, CoverRequest).filter(Branch.id == branch_id, (CoverRequest.status == OPEN) | (CoverRequest.closed_at > utcnow() - timedelta(days=DAYS_SEEN)))
    moment = local_now(account.company)
    return [_describe(request, moment) for request in _loaded(query).order_by(CoverRequest.start_date_time, CoverRequest.id).limit(100)]

def _get_open(db: Session, account: Account, request_id: int, to_publish: bool = False):
    request = get_visible(db, account, CoverRequest, request_id)
    lock_branch(db, request.branch_id, to_generate=to_publish)
    request = lock_row(db, request)
    if not _is_live(request, local_now(account.company)):
        raise CustomError(status.HTTP_409_CONFLICT, OVER)
    return request

def confirm_cover(db: Session, account: Account, request_id: int, employee_id: int):
    """
    The shift is of that person from now on. It does not matter whether they answered here or on the telephone.
    If the week is published, a new version changes only this: whatever else is being prepared stays unpublished.
    """
    request = _get_open(db, account, request_id, to_publish=True)
    shift = lock_row(db, request.shift)
    if not _is_live(request, local_now(account.company)):
        raise CustomError(status.HTTP_409_CONFLICT, OVER)
    employee = lock_row(db, get_visible(db, account, Employee, employee_id))
    if employee.id == request.absent_id:
        raise CustomError(status.HTTP_409_CONFLICT, "It is the person who is missing")
    validate_shift(db, account, employee, shift.role, shift.start_date_time, shift.end_date_time, ignored={shift.id})

    before = in_audit(shift)
    shift.employee, shift.is_pinned = employee, True
    shift.version += 1
    db.flush()
    record(db, account, "shift.updated", shift.id, before=before, after=in_audit(shift))
    _publish_only(db, account, request, shift)

    request.covered_by = employee
    _close(db, request, FILLED, told={employee.id})
    told = notify(db, "cover_confirmed", {employee.id: _data(request)})
    if request.date >= today(account.company) and request.absent_id:
        week_start = shift.date - timedelta(days=shift.date.weekday())
        notify(db, "schedule_changed", {request.absent_id: {"week_start": week_start.isoformat(), "dates": [shift.date.isoformat()]}})
    record(db, account, "cover.confirmed", request.id, shift_id=shift.id, employee_id=employee.id, told=told)
    db.commit()
    return _describe(request, local_now(account.company))

def _publish_only(db: Session, account: Account, request: CoverRequest, shift: Shift):
    week_start = shift.date - timedelta(days=shift.date.weekday())
    current = _published(db, request.branch_id, week_start)
    if not current:
        return
    last = db.query(ScheduleVersion.number).filter(ScheduleVersion.branch_id == request.branch_id, ScheduleVersion.week_start == week_start).order_by(ScheduleVersion.number.desc()).first()
    replaced = [old for old in current.shifts if old.date == shift.date and old.employee_id in (request.absent_id, shift.employee_id)]
    columns = [column.key for column in PublishedShift.__table__.columns if column.key not in ("id", "version_id")]
    shifts = [PublishedShift(**{key: getattr(old, key) for key in columns}) for old in current.shifts if old not in replaced]
    shifts.append(PublishedShift(
        start_date_time=shift.start_date_time, end_date_time=shift.end_date_time, date=shift.date,
        break_minutes=break_minutes(_minutes(shift.start_date_time, shift.end_date_time), shift.employee.is_minor),
        area_name=shift.role.area.name, role_name=shift.role.name or "", role_id=shift.role_id, employee_id=shift.employee_id,
    ))
    current.is_current = False
    db.flush()
    db.add(ScheduleVersion(
        branch_id=request.branch_id, week_start=week_start, number=last.number + 1, published_by_id=account.id,
        changes={"added": 1, "changed": 0, "removed": len(replaced)}, shifts=shifts,
    ))

def cancel_cover(db: Session, account: Account, request_id: int, comes_after_all: bool):
    request = _get_open(db, account, request_id)
    _close(db, request, CANCELLED)
    if comes_after_all and (lock := _noted(db, request.absent_id, request.date)):
        _take_back(db, account, lock)
    record(db, account, "cover.cancelled", request.id, shift_id=request.shift_id)
    db.commit()
    return _describe(request, local_now(account.company))

def _noted(db: Session, employee_id: int, day):
    """That they do not come that day."""
    return db.query(Lock).filter(Lock.employee_id == employee_id, Lock.locked_date == day, Lock.missed_minutes.is_not(None)).first()

def _take_back(db: Session, account: Account, lock: Lock):
    if lock.request_id or lock.reason_before:
        # That day was already blocked for another reason, and it still is
        lock.lock_reason, lock.missed_minutes, lock.reason_before = lock.reason_before or lock.lock_reason, None, None
        record(db, account, "absence.updated", lock.employee_id, date=lock.locked_date.isoformat())
    else:
        db.delete(lock)
        record(db, account, "absence.deleted", lock.employee_id, date=lock.locked_date.isoformat())

def comes_after_all(db: Session, account: Account, shift_id: int):
    """The same when nobody was asked, or when they are not being asked any more."""
    shift = get_visible(db, account, Shift, shift_id)
    lock_branch(db, shift.role.area.branch_id)
    lock_row(db, shift)
    lock = _noted(db, shift.employee_id, shift.date)
    if not lock:
        raise CustomError(status.HTTP_409_CONFLICT, CHANGED)
    close_of(db, account, shift.employee_id, [shift.date])
    _take_back(db, account, lock)
    db.commit()
    return get_cover(db, account, shift_id)


# What an employee does. Nothing here takes the id of an employee.

def _own(db: Session, account: Account):
    return db.query(CoverAnswer).join(CoverAnswer.request).filter(CoverAnswer.employee_id == account.employee_id)

def get_own_covers(db: Session, account: Account):
    """Those that wait for an answer, and what happened with the last ones that they had not refused."""
    moment = local_now(account.company)
    query = _own(db, account).filter(CoverRequest.end_date_time > moment, (CoverRequest.status == OPEN) | (CoverAnswer.answer == YES))
    query = query.options(joinedload(CoverAnswer.request).joinedload(CoverRequest.shift), joinedload(CoverAnswer.request).joinedload(CoverRequest.branch))
    found = [_describe_own(item, account, moment) for item in query.order_by(CoverRequest.start_date_time, CoverRequest.id).limit(50)]
    return [item for item in found if item["status"] != "closed" or item["answer"] == YES]

def _describe_own(item: CoverAnswer, account: Account, moment: datetime):
    request = item.request
    state = "open" if _is_live(request, moment) else "confirmed" if request.status == FILLED and request.covered_by_id == account.employee_id else "closed"
    return {
        "id": request.id, "status": state, "date": request.date, "start_date_time": request.start_date_time, "end_date_time": request.end_date_time,
        "area": request.area_name, "role": request.role_name, "branch": request.branch.address, "answer": item.answer,
    }

def answer_cover(db: Session, account: Account, request_id: int, answer: str):
    """They can change their mind until a manager decides."""
    item = _own(db, account).filter(CoverRequest.id == request_id).first()
    if not item:
        raise not_found(CoverRequest)
    request = lock_row(db, item.request)
    moment = local_now(account.company)
    if not _is_live(request, moment):
        raise CustomError(status.HTTP_409_CONFLICT, OVER)
    changed = item.answer != answer
    item.answer, item.answered_at = answer, utcnow()
    if changed:
        record(db, account, "cover.answered", request.id, employee_id=account.employee_id)
        asker = db.get(Account, request.created_by_id) if request.created_by_id else None
        # Once: whoever changes their mind ten times does not send ten emails. And not to somebody who no longer plans there.
        if asker and answer == YES and not item.is_told and (asker.role == OWNER or asker.branch_id == request.branch_id):
            item.is_told = True
            tell(db, asker, "cover_answered", name=account.employee.name, **_data(request))
    db.commit()
    return _describe_own(item, account, moment)
