from sqlalchemy.orm import Session
from sqlalchemy import extract
from app.schemas.shift import ShiftCreate, ShiftUpdate
from app.crud.role import get_role
from app.crud.employee import get_employee
from app.exceptions.customError import CustomError
from fastapi import status
from datetime import date, datetime, time, timedelta

from app.utils.error_handler import handle_exception
from app.utils.shift_rules import RULES, merge, open_intervals

def get_shift(db: Session, shift_id:int):
    from app.models.shift import Shift
    searched_shift = db.query(Shift).filter(Shift.id == shift_id).first()
    
    if not searched_shift:
        raise CustomError(status_code=status.HTTP_404_NOT_FOUND, detail="Shift not found")
    return searched_shift

def get_all_shifts(db:Session, skip: int = 0, limit: int = 100):
    from app.models.shift import Shift
    
    return db.query(Shift).offset(skip).limit(limit).all()

def get_employee_shifts_by_month_number(db: Session, month_number: int, year_number: int, employee_id: int):
    from app.models.shift import Shift

    return db.query(Shift).filter(extract('year', Shift.date) == year_number, extract('month', Shift.date) == month_number, Shift.employee_id == employee_id).all()

def validate_shift(db: Session, employee, role, start: datetime, end: datetime, shift_id: int | None = None):
    """Rules that every manual shift must meet. The weekly generator applies the same ones in its model."""
    from app.models.day_settings import DaySettings
    from app.models.lock import Lock
    from app.models.shift import Shift

    day = start.date()

    if role not in employee.roles:
        raise CustomError(status_code=status.HTTP_409_CONFLICT, detail="The employee does not have the role assigned")

    if start >= end:
        raise CustomError(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Shift end time must be after start time")

    if end - start > timedelta(minutes=RULES.max_shift_minutes):
        raise CustomError(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"A shift cannot be longer than {RULES.max_shift_minutes // 60} hours")

    # The shift may belong to the previous day's opening, if it closes after midnight.
    settings = {item.week_day: item for item in db.query(DaySettings).filter(DaySettings.branch_id == role.area.branch_id)}
    midnight = datetime.combine(day, time())
    openings = merge(open_intervals(role.area, settings, range(-1, 2), day.weekday()))
    if not any(midnight + timedelta(minutes=opening) <= start and end <= midnight + timedelta(minutes=closing) for opening, closing in openings):
        raise CustomError(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="The shift is outside the working hours of the area")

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

def create_shift(db: Session, shift: ShiftCreate):
    from app.models.shift import Shift
    
    try:
        searched_employee = get_employee(db, shift.employee_id)
        
        searched_role = get_role(db, shift.role_id)
        
        if shift.date != shift.start_date_time.date():
            raise CustomError(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="The shift date must match its start date")
        
        validate_shift(db, searched_employee, searched_role, shift.start_date_time, shift.end_date_time)
        
        created_shift = Shift(start_date_time= shift.start_date_time, end_date_time= shift.end_date_time, date= shift.date, employee_id= shift.employee_id, role_id= shift.role_id)
        
        db.add(created_shift)
        db.commit()
        db.refresh(created_shift)
        
        return created_shift
    except Exception as e:
        db.rollback()
        handle_exception(e, "Internal error creating the shift")

def update_shift(db: Session, shift_id: int, shift: ShiftUpdate):
    try:
        searched_shift = get_shift(db, shift_id)

        updated_data = shift.model_dump(exclude_unset=True, exclude_none=True)
        
        employee = get_employee(db, updated_data.get("employee_id", searched_shift.employee_id))
        role = get_role(db, updated_data.get("role_id", searched_shift.role_id))
        start = updated_data.get("start_date_time", searched_shift.start_date_time)
        end = updated_data.get("end_date_time", searched_shift.end_date_time)
        
        validate_shift(db, employee, role, start, end, shift_id=shift_id)
        
        for key, value in updated_data.items():
            setattr(searched_shift, key, value)
        searched_shift.date = start.date()
            
        db.commit()
        db.refresh(searched_shift)
        
        return searched_shift
    except Exception as e:
        db.rollback()
        handle_exception(e, "Internal error updating the branch")

def delete_shift(db: Session, shift_id: int):
    try:
        searched_shift = get_shift(db, shift_id)
        
        db.delete(searched_shift)
        db.commit()
        
        return searched_shift
    except Exception as e:
        db.rollback()
        handle_exception(e, "Internal error deleting the shift")