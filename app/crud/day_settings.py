from sqlalchemy.orm import Session

from app.auth.scope import get_visible, lock_branch, not_found, visible
from app.crud.audit import record
from app.models import Account, Branch, DaySettings
from app.schemas.day_settings import SettingsUpdate


def get_all_branch_days_settings(db: Session, account: Account, branch_id: int):
    get_visible(db, account, Branch, branch_id)
    return visible(db, account, DaySettings).filter(Branch.id == branch_id).order_by(DaySettings.week_day).all()

def get_day_settings(db: Session, account: Account, branch_id: int, week_day: int):
    for day_settings in get_all_branch_days_settings(db, account, branch_id):
        if day_settings.week_day == week_day:
            return day_settings
    raise not_found(DaySettings)

def update_day_settings(db: Session, account: Account, branch_id: int, week_day: int, day_settings: SettingsUpdate):
    searched_day_settings = get_day_settings(db, account, branch_id, week_day)
    lock_branch(db, branch_id)

    for key, value in day_settings.model_dump(exclude_unset=True, exclude_none=True).items():
        setattr(searched_day_settings, key, value)
    record(db, account, "day_settings.updated", branch_id, week_day=week_day)
    db.commit()
    return searched_day_settings
