from datetime import datetime, time, timedelta

from fastapi import status
from sqlalchemy import extract
from sqlalchemy.orm import Session

from app.auth.scope import get_visible, lock_branch, lock_row, visible
from app.exceptions.customError import CustomError
from app.models import Account, DaySettings, Employee, Lock, Role, Shift
from app.schemas.shift import ShiftCreate, ShiftUpdate
from app.utils.shift_rules import RULES, merge, open_intervals


def get_shift(db: Session, account: Account, shift_id: int):
    return get_visible(db, account, Shift, shift_id)

def get_all_shifts(db: Session, account: Account, skip: int, limit: int):
    return visible(db, account, Shift).order_by(Shift.id).offset(skip).limit(limit).all()

def get_employee_shifts_by_month_number(db: Session, account: Account, month_number: int, year_number: int, employee_id: int):
    get_visible(db, account, Employee, employee_id)
    return visible(db, account, Shift).filter(
        extract('year', Shift.date) == year_number, extract('month', Shift.date) == month_number, Shift.employee_id == employee_id
    ).order_by(Shift.id).all()

def validate_shift(db: Session, employee, role, start: datetime, end: datetime, shift_id: int | None = None):
    """
    Rules that every manual shift must meet. The weekly generator applies the same ones in its model.
    The employee's row must be locked: otherwise two shifts saved at once would not see each other.
    """
    day = start.date()

    if role not in employee.roles:
        raise CustomError(status_code=status.HTTP_409_CONFLICT, detail="The employee does not have the role assigned")

    if role.area.branch_id != employee.branch_id:
        raise CustomError(status_code=status.HTTP_409_CONFLICT, detail="The role must belong to the same branch as the employee")

    if start >= end:
        raise CustomError(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Shift end time must be after start time")

    if end - start > timedelta(minutes=RULES.max_shift_minutes):
        raise CustomError(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"A shift cannot be longer than {RULES.max_shift_minutes // 60} hours")

    # The shift may belong to the previous day's opening, if it closes after midnight.
    settings = {item.week_day: item for item in db.query(DaySettings).filter(DaySettings.branch_id == role.area.branch_id)}
    midnight = datetime.combine(day, time())
    openings = merge(open_intervals(role.area, settings, range(-1, 2), day.weekday()))
    if not any(midnight + timedelta(minutes=opening) <= start and end <= midnight + timedelta(minutes=closing) for opening, closing in openings):
        raise CustomError(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="The shift is outside the working hours of the area")

    if db.query(Lock).filter(Lock.employee_id == employee.id, Lock.locked_date == day).first():
        raise CustomError(status_code=status.HTTP_409_CONFLICT, detail="The employee has that day blocked")

    rest = timedelta(minutes=RULES.min_rest_minutes)
    nearby = db.query(Shift).filter(Shift.employee_id == employee.id, Shift.date >= day - timedelta(days=1), Shift.date <= day + timedelta(days=1))
    for other in nearby:
        if other.id == shift_id:
            continue
        if other.date == day:
            raise CustomError(status_code=status.HTTP_409_CONFLICT, detail="The employee already has a shift for that day")
        if start < other.end_date_time + rest and other.start_date_time < end + rest:
            raise CustomError(status_code=status.HTTP_409_CONFLICT, detail=f"The employee must rest {RULES.min_rest_minutes // 60} hours between shifts")

def create_shift(db: Session, account: Account, shift: ShiftCreate):
    searched_employee = get_visible(db, account, Employee, shift.employee_id)
    searched_role = get_visible(db, account, Role, shift.role_id)

    if shift.date != shift.start_date_time.date():
        raise CustomError(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="The shift date must match its start date")

    lock_branch(db, searched_employee.branch_id)
    lock_row(db, searched_employee)
    validate_shift(db, searched_employee, searched_role, shift.start_date_time, shift.end_date_time)

    created_shift = Shift(**shift.model_dump())
    db.add(created_shift)
    db.commit()
    return created_shift

def update_shift(db: Session, account: Account, shift_id: int, shift: ShiftUpdate):
    searched_shift = get_shift(db, account, shift_id)
    lock_branch(db, searched_shift.role.area.branch_id)
    lock_row(db, searched_shift)

    updated_data = shift.model_dump(exclude_unset=True, exclude_none=True)
    employee = get_visible(db, account, Employee, updated_data.get("employee_id", searched_shift.employee_id))
    role = get_visible(db, account, Role, updated_data.get("role_id", searched_shift.role_id))
    start = updated_data.get("start_date_time", searched_shift.start_date_time)
    end = updated_data.get("end_date_time", searched_shift.end_date_time)

    lock_branch(db, employee.branch_id)
    lock_row(db, employee)
    validate_shift(db, employee, role, start, end, shift_id=shift_id)

    for key, value in updated_data.items():
        setattr(searched_shift, key, value)
    searched_shift.date = start.date()
    db.commit()
    return searched_shift

def delete_shift(db: Session, account: Account, shift_id: int):
    searched_shift = get_shift(db, account, shift_id)
    lock_branch(db, searched_shift.role.area.branch_id)

    db.delete(searched_shift)
    db.commit()
    return searched_shift
