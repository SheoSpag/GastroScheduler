"""
What each account may see. Every query on the tenants' data starts in `visible`, so something of
another company, or of another branch for a manager, does not exist for them: it is always a 404.
"""
from fastapi import status
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.db.errors import LOCKED, error_code
from app.exceptions.customError import CustomError
from app.models import Account, Announcement, Area, Branch, Company, CoverRequest, DaySettings, Employee, Lock, Role, ScheduleVersion, SetupGuide, Shift, TimeEntry, TimeOffRequest
from app.models.account import MANAGER, OWNER

# How to get from each table to its branch. A shift belongs to the branch where it is worked.
PATH_TO_BRANCH = {
    Branch: (),
    Area: (Area.branch,),
    DaySettings: (DaySettings.branch,),
    Employee: (Employee.branch,),
    Role: (Role.area, Area.branch),
    Lock: (Lock.employee, Employee.branch),
    Shift: (Shift.role, Role.area, Area.branch),
    TimeOffRequest: (TimeOffRequest.employee, Employee.branch),
    ScheduleVersion: (ScheduleVersion.branch,),
    Announcement: (Announcement.branch,),
    SetupGuide: (SetupGuide.branch,),
    TimeEntry: (TimeEntry.branch,),
    CoverRequest: (CoverRequest.branch,),
}
NAMES = {DaySettings: "Day settings", TimeOffRequest: "Request", ScheduleVersion: "Version", TimeEntry: "Time entry", CoverRequest: "Request"}


def not_found(model):
    return CustomError(status.HTTP_404_NOT_FOUND, f"{NAMES.get(model, model.__name__)} not found")


def forbidden():
    return CustomError(status.HTTP_403_FORBIDDEN, "You do not have permission to do this")


def visible(db: Session, account: Account, model):
    if account.role not in (OWNER, MANAGER):
        raise forbidden()
    query = db.query(model)
    for step in PATH_TO_BRANCH[model]:
        query = query.join(step)
    query = query.filter(Branch.company_id == account.company_id)
    return query if account.role == OWNER else query.filter(Branch.id == account.branch_id)


def get_visible(db: Session, account: Account, model, row_id: int):
    row = visible(db, account, model).filter(model.id == row_id).first()
    if not row:
        raise not_found(model)
    return row


def get_visible_company(db: Session, account: Account, company_id: int):
    if company_id != account.company_id:
        raise not_found(Company)
    return account.company


def lock_row(db: Session, row):
    """Reads the row again and keeps others from changing it until the transaction ends."""
    model = type(row)
    locked = db.query(model).filter(model.id == row.id).populate_existing().with_for_update(key_share=True).one_or_none()
    if not locked:
        raise not_found(model)
    return locked


def lock_branch(db: Session, branch_id: int, to_generate: bool = False):
    """
    Whoever generates or publishes a schedule holds the branch alone, for up to a minute. Whoever changes something
    the generator has already read holds it together with others. Nobody waits: it is an error at once.
    Reading, and creating areas, roles and employees, is always possible.
    """
    kind = {"key_share": True} if to_generate else {"read": True}
    try:
        branch = db.query(Branch).filter(Branch.id == branch_id).populate_existing().with_for_update(nowait=True, **kind).one_or_none()
    except OperationalError as e:
        if error_code(e) not in LOCKED:
            raise
        raise CustomError(status.HTTP_409_CONFLICT, "The schedule of this branch is being generated or published. Try again in a moment") from e
    if not branch:
        raise not_found(Branch)
    return branch
