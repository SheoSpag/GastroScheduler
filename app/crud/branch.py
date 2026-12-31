from datetime import date, time

from fastapi import status
from sqlalchemy.orm import Session, selectinload

from app.auth.scope import get_visible, get_visible_company, lock_branch, visible
from app.crud.audit import forget_people, record
from app.crud.limits import MAX_BRANCHES, check_room
from app.exceptions.customError import CustomError
from app.models import Account, Area, Branch, DaySettings, Employee, Lock, Role, Shift
from app.schemas.branch import BranchCreate, BranchUpdate
from app.schemas.shift import ShiftOut

MAX_SHIFT_DAYS = 62


def get_branch(db: Session, account: Account, branch_id: int):
    return get_visible(db, account, Branch, branch_id)

def get_branches(db: Session, account: Account, skip: int, limit: int):
    return visible(db, account, Branch).order_by(Branch.id).offset(skip).limit(limit).all()

def _inside(db: Session, account: Account, model, branch_id: int):
    """What the branch has of that model, after checking that the account may see the branch."""
    get_branch(db, account, branch_id)
    return visible(db, account, model).filter(Branch.id == branch_id)

def get_branch_employees(db: Session, account: Account, branch_id: int, skip: int, limit: int):
    query = _inside(db, account, Employee, branch_id).options(selectinload(Employee.roles), selectinload(Employee.account), selectinload(Employee.bonuses))
    return query.order_by(Employee.id).offset(skip).limit(limit).all()

def get_branch_base(db: Session, account: Account, branch_id: int, since: date):
    """What every screen needs, in one answer. The absences are those since that day: the history can be years long."""
    get_branch(db, account, branch_id)
    def all_of(model, order, *options):
        return visible(db, account, model).filter(Branch.id == branch_id).options(*options).order_by(order).all()
    return {
        "areas": all_of(Area, Area.id), "roles": all_of(Role, Role.id), "settings": all_of(DaySettings, DaySettings.week_day),
        "employees": all_of(Employee, Employee.id, selectinload(Employee.roles), selectinload(Employee.account), selectinload(Employee.bonuses)),
        "locks": visible(db, account, Lock).filter(Branch.id == branch_id, Lock.locked_date >= since).order_by(Lock.id).all(),
    }

def get_branch_locks(db: Session, account: Account, branch_id: int, first: date | None, last: date | None, skip: int, limit: int):
    query = _inside(db, account, Lock, branch_id)
    if first:
        query = query.filter(Lock.locked_date >= first)
    if last:
        query = query.filter(Lock.locked_date <= last)
    return query.order_by(Lock.id).offset(skip).limit(limit).all()

def get_branch_areas(db: Session, account: Account, branch_id: int, skip: int, limit: int):
    return _inside(db, account, Area, branch_id).order_by(Area.id).offset(skip).limit(limit).all()

def get_branch_roles(db: Session, account: Account, branch_id: int, skip: int, limit: int):
    return _inside(db, account, Role, branch_id).order_by(Role.id).offset(skip).limit(limit).all()

SHIFT_COLUMNS = [getattr(Shift, name) for name in ShiftOut.model_fields]

def get_branch_shifts(db: Session, account: Account, branch_id: int, first: date, last: date):
    query = _inside(db, account, Shift, branch_id)
    if last < first:
        raise CustomError(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="The end of the range must not be before its start")
    if (last - first).days >= MAX_SHIFT_DAYS:
        raise CustomError(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"The range cannot be longer than {MAX_SHIFT_DAYS} days")
    # Only read, and there can be thousands: rows take half the time of objects.
    return query.filter(Shift.date >= first, Shift.date <= last).order_by(Shift.start_date_time, Shift.id).with_entities(*SHIFT_COLUMNS).all()

def create_branch(db: Session, account: Account, branch: BranchCreate):
    get_visible_company(db, account, branch.company_id)
    check_room(db, Branch, Branch.company_id == branch.company_id, MAX_BRANCHES)

    created_branch = Branch(address=branch.address, company_id=branch.company_id)
    created_branch.days_settings = [
        DaySettings(week_day=day, morning_intensity=0, afternoon_intensity=0, evening_intensity=0, opening=time(), closing=time())
        for day in range(7)
    ]
    db.add(created_branch)
    db.flush()
    record(db, account, "branch.created", created_branch.id)
    db.commit()
    return created_branch

def update_branch(db: Session, account: Account, branch_id: int, branch: BranchUpdate):
    searched_branch = get_branch(db, account, branch_id)
    if branch.company_id is not None:
        get_visible_company(db, account, branch.company_id)
    lock_branch(db, branch_id)

    if branch.address is not None:
        searched_branch.address = branch.address
        record(db, account, "branch.updated", branch_id, fields=["address"])
    db.commit()
    return searched_branch

def delete_branch(db: Session, account: Account, branch_id: int):
    searched_branch = get_branch(db, account, branch_id)
    lock_branch(db, branch_id)

    counts = {model.__tablename__: _inside(db, account, model, branch_id).count() for model in (Employee, Shift)}
    forget_people(db, account, [employee_id for employee_id, in _inside(db, account, Employee, branch_id).with_entities(Employee.id)])
    db.delete(searched_branch)
    record(db, account, "branch.deleted", branch_id, deleted=counts)
    db.commit()
    return searched_branch
