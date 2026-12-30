from datetime import datetime, time, timedelta

from fastapi import status
from sqlalchemy import extract
from sqlalchemy.orm import Session

from app.auth.scope import get_visible, lock_branch, lock_row, visible
from app.crud.audit import record
from app.exceptions.customError import CustomError
from app.models import Account, DaySettings, Employee, Lock, Role, Shift
from app.schemas.shift import ShiftCreate, ShiftUpdate
from app.utils.clock import now
from app.utils.shift_rules import MINOR_EARLIEST, MINOR_LATEST, MINOR_REST_MINUTES, MINOR_SHIFT_MINUTES, SchedulingRules, merge, open_intervals


def get_shift(db: Session, account: Account, shift_id: int):
    return get_visible(db, account, Shift, shift_id)

def get_all_shifts(db: Session, account: Account, skip: int, limit: int):
    return visible(db, account, Shift).order_by(Shift.id).offset(skip).limit(limit).all()

def get_employee_shifts_by_month_number(db: Session, account: Account, month_number: int, year_number: int, employee_id: int):
    get_visible(db, account, Employee, employee_id)
    return visible(db, account, Shift).filter(
        extract('year', Shift.date) == year_number, extract('month', Shift.date) == month_number, Shift.employee_id == employee_id
    ).order_by(Shift.id).all()

def _hours(minutes: int) -> str:
    return f"{minutes / 60:g}"

def find_problems(employee, role, start: datetime, end: datetime, openings, is_blocked: bool, others, rules: SchedulingRules, is_record: bool = False):
    """
    The rules that a shift does not meet, as (status code, text). The weekly generator applies the same ones in
    its model. `openings` are minutes from the midnight of its day and `others` the shifts of that person from
    the day before to the day after. If it `is_record` of what that person already worked, it does not matter
    that they have left since, or changed jobs.
    """
    conflict, invalid = status.HTTP_409_CONFLICT, status.HTTP_422_UNPROCESSABLE_CONTENT
    midnight = datetime.combine(start.date(), time())

    if not is_record:
        if not employee.is_active:
            yield conflict, "The employee is not active"
        if role not in employee.roles:
            yield conflict, "The employee does not have the role assigned"
        if role.area.branch_id != employee.branch_id:
            yield conflict, "The role must belong to the same branch as the employee"
    if start >= end:
        yield invalid, "Shift end time must be after start time"
        return

    longest, rest = rules.max_shift_minutes, rules.min_rest_minutes
    if employee.is_minor:
        longest, rest = min(longest, MINOR_SHIFT_MINUTES), max(rest, MINOR_REST_MINUTES)
        if start < midnight + timedelta(minutes=MINOR_EARLIEST) or end > midnight + timedelta(minutes=MINOR_LATEST):
            yield conflict, "Someone under 18 can only work between 6:00 and 22:00"
    if end - start > timedelta(minutes=longest):
        yield invalid, f"A shift cannot be longer than {_hours(longest)} hours"
    if not any(midnight + timedelta(minutes=opening) <= start and end <= midnight + timedelta(minutes=closing) for opening, closing in openings):
        yield invalid, "The shift is outside the working hours of the area"
    if is_blocked:
        yield conflict, "The employee has that day blocked"

    for other in others:
        if other.date == start.date():
            yield conflict, "The employee already has a shift for that day"
        elif start < other.end_date_time + timedelta(minutes=rest) and other.start_date_time < end + timedelta(minutes=rest):
            yield conflict, f"The employee must rest {_hours(rest)} hours between shifts"

def openings_of(area, settings, day):
    """When the area is open around a day. A shift may belong to the previous day's opening, if it closes after midnight."""
    return merge(open_intervals(area, settings, range(-1, 2), day.weekday()))

def validate_shift(db: Session, account: Account, employee, role, start: datetime, end: datetime, ignored=frozenset(), is_record: bool = False):
    """
    The employee's row must be locked: otherwise two shifts saved at once would not see each other.
    `ignored` are the ids of the shifts that stop being as they are saved.
    """
    day = start.date()
    settings = {item.week_day: item for item in db.query(DaySettings).filter(DaySettings.branch_id == role.area.branch_id)}
    nearby = db.query(Shift).filter(Shift.employee_id == employee.id, Shift.date >= day - timedelta(days=1), Shift.date <= day + timedelta(days=1))
    problems = find_problems(
        employee, role, start, end, openings_of(role.area, settings, day),
        is_blocked=db.query(Lock.id).filter(Lock.employee_id == employee.id, Lock.locked_date == day).first() is not None,
        others=[other for other in nearby if other.id not in ignored], rules=account.company.rules, is_record=is_record,
    )
    if problem := next(problems, None):
        raise CustomError(*problem)

def in_audit(shift: Shift):
    return {"employee_id": shift.employee_id, "role_id": shift.role_id, "start": shift.start_date_time.isoformat(), "end": shift.end_date_time.isoformat()}

def check_version(shift: Shift, seen: int | None):
    if seen is not None and seen != shift.version:
        raise CustomError(status_code=status.HTTP_409_CONFLICT, detail="Someone else has just changed this shift. Reload and try again")

def create_shift(db: Session, account: Account, shift: ShiftCreate):
    searched_employee = get_visible(db, account, Employee, shift.employee_id)
    searched_role = get_visible(db, account, Role, shift.role_id)

    if shift.date != shift.start_date_time.date():
        raise CustomError(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="The shift date must match its start date")

    lock_branch(db, searched_employee.branch_id)
    lock_row(db, searched_employee)
    validate_shift(db, account, searched_employee, searched_role, shift.start_date_time, shift.end_date_time)

    created_shift = Shift(**shift.model_dump())
    db.add(created_shift)
    db.flush()
    record(db, account, "shift.created", created_shift.id, after=in_audit(created_shift))
    db.commit()
    return created_shift

def update_shift(db: Session, account: Account, shift_id: int, shift: ShiftUpdate):
    searched_shift = get_shift(db, account, shift_id)
    lock_branch(db, searched_shift.role.area.branch_id)
    lock_row(db, searched_shift)
    before = in_audit(searched_shift)

    updated_data = shift.model_dump(exclude_unset=True, exclude_none=True)
    check_version(searched_shift, updated_data.pop("version", None))
    employee = get_visible(db, account, Employee, updated_data.get("employee_id", searched_shift.employee_id))
    role = get_visible(db, account, Role, updated_data.get("role_id", searched_shift.role_id))
    start = updated_data.get("start_date_time", searched_shift.start_date_time)
    end = updated_data.get("end_date_time", searched_shift.end_date_time)

    lock_branch(db, employee.branch_id)
    lock_row(db, employee)
    if updated_data.keys() - {"is_pinned"}:  # pinning changes nothing of the shift itself
        same = (employee.id, role.id) == (searched_shift.employee_id, searched_shift.role_id)
        moment = now(account.company)
        is_record = same and searched_shift.end_date_time <= moment and end <= moment
        validate_shift(db, account, employee, role, start, end, ignored={shift_id}, is_record=is_record)

    for key, value in updated_data.items():
        setattr(searched_shift, key, value)
    searched_shift.date = start.date()
    searched_shift.version += 1
    record(db, account, "shift.updated", shift_id, before=before, after=in_audit(searched_shift))
    db.commit()
    return searched_shift

def delete_shift(db: Session, account: Account, shift_id: int):
    searched_shift = get_shift(db, account, shift_id)
    lock_branch(db, searched_shift.role.area.branch_id)

    record(db, account, "shift.deleted", shift_id, before=in_audit(searched_shift))
    db.delete(searched_shift)
    db.commit()
    return searched_shift
