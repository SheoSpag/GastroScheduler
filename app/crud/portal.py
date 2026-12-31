"""What an employee sees. It always starts from their own account: no function takes the id of an employee."""
from datetime import date

from fastapi import status
from sqlalchemy.orm import Session, joinedload

from app.crud.branch import MAX_SHIFT_DAYS
from app.crud.missed import still_missed
from app.exceptions.customError import CustomError
from app.models import Account, Lock, PublishedShift, ScheduleVersion
from app.schemas.portal import PreferencesUpdate


def get_own_shifts(db: Session, account: Account, first: date, last: date):
    if last < first:
        raise CustomError(status.HTTP_422_UNPROCESSABLE_CONTENT, "The end of the range must not be before its start")
    if (last - first).days >= MAX_SHIFT_DAYS:
        raise CustomError(status.HTTP_422_UNPROCESSABLE_CONTENT, f"The range cannot be longer than {MAX_SHIFT_DAYS} days")
    query = db.query(PublishedShift).join(PublishedShift.version).filter(
        ScheduleVersion.is_current, PublishedShift.employee_id == account.employee_id, PublishedShift.date >= first, PublishedShift.date <= last,
    ).options(joinedload(PublishedShift.version).joinedload(ScheduleVersion.branch))
    return [
        {
            "id": shift.id, "date": shift.date, "start_date_time": shift.start_date_time, "end_date_time": shift.end_date_time,
            "break_minutes": shift.break_minutes, "area": shift.area_name, "role": shift.role_name, "branch": shift.version.branch.address,
        }
        for shift in query.order_by(PublishedShift.start_date_time)
    ]

def get_published_weeks(db: Session, account: Account, first: date, last: date):
    """Which weeks of their branch are already published, to tell a free week from one that is not known yet."""
    versions = db.query(ScheduleVersion).filter(
        ScheduleVersion.is_current, ScheduleVersion.branch_id == account.employee.branch_id, ScheduleVersion.week_start >= first, ScheduleVersion.week_start <= last,
    )
    return versions.order_by(ScheduleVersion.week_start).limit(20).all()

def get_own_absences(db: Session, account: Account, first: date, last: date):
    query = db.query(Lock).filter(Lock.employee_id == account.employee_id, Lock.locked_date >= first, Lock.locked_date <= last)
    locks = query.order_by(Lock.locked_date).limit(400).all()
    left = still_missed(db, locks)
    return [{"locked_date": lock.locked_date, "lock_reason": lock.lock_reason, "missed_minutes": left.get(lock.id)} for lock in locks]

def update_preferences(db: Session, account: Account, data: PreferencesUpdate):
    for key, value in data.model_dump(exclude_unset=True, exclude_none=True).items():
        setattr(account, key, value)
    db.commit()
    return account
