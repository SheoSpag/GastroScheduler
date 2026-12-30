from fastapi import status
from sqlalchemy.orm import Session

from app.auth.scope import get_visible, lock_branch, lock_row, visible
from app.crud.audit import record
from app.crud.limits import MAX_AREAS, check_room
from app.exceptions.customError import CustomError
from app.models import Account, Area, AreaPeak, Branch, Role, Shift
from app.schemas.area import AreaCreate, AreaUpdate, Peak


def get_area(db: Session, account: Account, area_id: int):
    return get_visible(db, account, Area, area_id)

def get_areas(db: Session, account: Account, skip: int, limit: int):
    return visible(db, account, Area).order_by(Area.id).offset(skip).limit(limit).all()

def _check_staff(minimum: int, maximum: int):
    if minimum > maximum:
        raise CustomError(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Minimum staff cannot be greater than maximum staff")

def new_area(db: Session, account: Account, area: AreaCreate):
    """Without its commit, for whoever creates it together with other things."""
    _check_staff(area.minimum_staff, area.maximum_staff)
    check_room(db, Area, Area.branch_id == area.branch_id, MAX_AREAS)

    created_area = Area(**area.model_dump())
    db.add(created_area)
    db.flush()
    record(db, account, "area.created", created_area.id, branch_id=area.branch_id)
    return created_area

def create_area(db: Session, account: Account, area: AreaCreate):
    get_visible(db, account, Branch, area.branch_id)
    created_area = new_area(db, account, area)
    db.commit()
    return created_area

def update_area(db: Session, account: Account, area_id: int, area: AreaUpdate):
    searched_area = get_area(db, account, area_id)
    lock_branch(db, searched_area.branch_id)
    lock_row(db, searched_area)

    # Only the emoji can be cleared with null: it goes back to the one of the name
    update_data = {key: value for key, value in area.model_dump(exclude_unset=True).items() if value is not None or key == "emoji"}
    for key, value in update_data.items():
        setattr(searched_area, key, value)
    _check_staff(searched_area.minimum_staff, searched_area.maximum_staff)
    check_peaks(searched_area.peaks, searched_area.maximum_staff)
    record(db, account, "area.updated", area_id, fields=sorted(update_data))

    db.commit()
    return searched_area

def check_peaks(peaks, maximum: int):
    for peak in peaks:
        if peak.minimum_staff > maximum:
            raise CustomError(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Minimum staff cannot be greater than maximum staff")
        if peak.start_time == peak.end_time:
            raise CustomError(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="A peak must end at another time than it starts")
        if any(moment.minute % 30 for moment in (peak.start_time, peak.end_time)):
            raise CustomError(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Peaks start and end at the hour or half past")

def set_peaks(db: Session, account: Account, area_id: int, peaks: list[Peak]):
    """All of them at once: what is not sent is deleted."""
    searched_area = get_area(db, account, area_id)
    lock_branch(db, searched_area.branch_id)
    lock_row(db, searched_area)
    check_peaks(peaks, searched_area.maximum_staff)

    searched_area.peaks = [AreaPeak(**peak.model_dump()) for peak in peaks]
    record(db, account, "area.peaks_updated", area_id, peaks=len(peaks))
    db.commit()
    return searched_area

def delete_area(db: Session, account: Account, area_id: int):
    searched_area = get_area(db, account, area_id)
    lock_branch(db, searched_area.branch_id)

    lost = db.query(Shift.id).join(Role, Shift.role_id == Role.id).filter(Role.area_id == area_id).count()
    db.delete(searched_area)
    record(db, account, "area.deleted", area_id, branch_id=searched_area.branch_id, shifts_deleted=lost)
    db.commit()
    return searched_area
