from fastapi import status
from sqlalchemy.orm import Session

from app.auth.scope import get_visible, lock_branch, lock_row, visible
from app.exceptions.customError import CustomError
from app.models import Account, Area, Branch
from app.schemas.area import AreaCreate, AreaUpdate


def get_area(db: Session, account: Account, area_id: int):
    return get_visible(db, account, Area, area_id)

def get_areas(db: Session, account: Account, skip: int, limit: int):
    return visible(db, account, Area).order_by(Area.id).offset(skip).limit(limit).all()

def _check_staff(minimum: int, maximum: int):
    if minimum > maximum:
        raise CustomError(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Minimum staff cannot be greater than maximum staff")

def create_area(db: Session, account: Account, area: AreaCreate):
    get_visible(db, account, Branch, area.branch_id)
    _check_staff(area.minimum_staff, area.maximum_staff)

    created_area = Area(**area.model_dump())
    db.add(created_area)
    db.commit()
    return created_area

def update_area(db: Session, account: Account, area_id: int, area: AreaUpdate):
    searched_area = get_area(db, account, area_id)
    lock_branch(db, searched_area.branch_id)
    lock_row(db, searched_area)

    update_data = area.model_dump(exclude_unset=True, exclude_none=True)
    for key, value in update_data.items():
        setattr(searched_area, key, value)
    _check_staff(searched_area.minimum_staff, searched_area.maximum_staff)

    db.commit()
    return searched_area

def delete_area(db: Session, account: Account, area_id: int):
    searched_area = get_area(db, account, area_id)
    lock_branch(db, searched_area.branch_id)

    db.delete(searched_area)
    db.commit()
    return searched_area
