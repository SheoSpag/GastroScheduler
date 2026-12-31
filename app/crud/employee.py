from fastapi import status
from sqlalchemy.orm import Session

from app.auth.scope import forbidden, get_visible, lock_branch, lock_row, visible
from app.crud.account import end_sessions
from app.crud.audit import forget_people, record
from app.crud.limits import MAX_EMPLOYEES, check_room
from app.db.errors import commit_unique
from app.exceptions.customError import CustomError
from app.models import Account, Branch, Employee, EmployeeBonus, Lock, PublishedShift, Role, ScheduleVersion, Shift
from app.models.account import OWNER
from app.schemas.employee import Bonus, EmployeeCreate, EmployeeUpdate
from app.utils.clock import now


CAN_BE_EMPTY = {"hourly_wage", "monthly_salary", "preferred_role_id", "preferred_days", "preferred_band"}  # with null


def get_employee(db: Session, account: Account, employee_id: int):
    return get_visible(db, account, Employee, employee_id)

def get_all_employees(db: Session, account: Account, skip: int, limit: int):
    return visible(db, account, Employee).order_by(Employee.id).offset(skip).limit(limit).all()

def get_employee_locks(db: Session, account: Account, employee_id: int, skip: int, limit: int):
    get_employee(db, account, employee_id)
    return visible(db, account, Lock).filter(Lock.employee_id == employee_id).order_by(Lock.id).offset(skip).limit(limit).all()

def get_employee_roles(db: Session, account: Account, employee_id: int, skip: int, limit: int):
    get_employee(db, account, employee_id)
    return visible(db, account, Role).filter(Role.employees.any(Employee.id == employee_id)).order_by(Role.id).offset(skip).limit(limit).all()

def _upcoming_shifts(db: Session, account: Account, employee_id: int):
    return db.query(Shift.id).filter(Shift.employee_id == employee_id, Shift.end_date_time > now(account.company))

def _check_nothing_is_published(db: Session, account: Account, employee_id: int):
    """What they were told they would work must be cancelled and published first, so that they hear about it."""
    published = db.query(PublishedShift.id).join(ScheduleVersion).filter(
        ScheduleVersion.is_current, PublishedShift.employee_id == employee_id, PublishedShift.end_date_time > now(account.company),
    )
    if published.first():
        raise CustomError(status_code=status.HTTP_409_CONFLICT, detail="The employee still has published shifts. Remove them and publish the week first")

def _settle_pay(employee: Employee, sent: dict):
    """Only the amount of the way they are paid is kept: the other one would be there without anybody seeing it."""
    other = "hourly_wage" if employee.pay_type == "salary" else "monthly_salary"
    if sent.get(other) is not None:
        raise CustomError(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="That amount is not for the way they are paid")
    setattr(employee, other, None)

def _settle_preferences(employee: Employee, sent: dict):
    """The role that they prefer is always one of theirs."""
    if employee.preferred_role_id is not None and employee.preferred_role_id not in employee.role_ids:
        if sent.get("preferred_role_id") is not None:
            raise CustomError(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="The preferred role must be one that they have")
        employee.preferred_role_id = None
    employee.preferred_days = employee.preferred_days or None

def _check_role(role: Role, branch_id: int):
    if role.area.branch_id != branch_id:
        raise CustomError(status_code=status.HTTP_409_CONFLICT, detail="The role must belong to the same branch as the employee")

def _set_roles(db: Session, account: Account, employee: Employee, role_ids: list[int], branch_id: int):
    """Exactly those, with the same checks as one by one. Says how many changed."""
    old, wanted = set(employee.role_ids), set(role_ids)
    for role_id in sorted(wanted - old):
        role = get_visible(db, account, Role, role_id)
        _check_role(role, branch_id)
        add_role(db, account, employee, role)
    for role in [role for role in employee.roles if role.id in old - wanted]:
        _remove_role(db, account, employee, role)
    return len(old ^ wanted)

def _check_no_shifts_as(db: Session, account: Account, employee_id: int, role_id: int):
    if _upcoming_shifts(db, account, employee_id).filter(Shift.role_id == role_id).first():
        raise CustomError(status_code=status.HTTP_409_CONFLICT, detail="The employee still has upcoming shifts with that role")

def add_role(db: Session, account: Account, employee: Employee, role: Role):
    employee.roles.append(role)
    record(db, account, "employee.role_added", employee.id, role_id=role.id)

def _remove_role(db: Session, account: Account, employee: Employee, role: Role):
    _check_no_shifts_as(db, account, employee.id, role.id)
    employee.roles.remove(role)
    record(db, account, "employee.role_removed", employee.id, role_id=role.id)

def take_role_away(db: Session, account: Account, employee: Employee, role: Role):
    _remove_role(db, account, employee, role)
    _settle_preferences(employee, {})

def create_employee(db: Session, account: Account, employee: EmployeeCreate):
    get_visible(db, account, Branch, employee.branch_id)
    check_room(db, Employee, Employee.branch_id == employee.branch_id, MAX_EMPLOYEES)

    sent = employee.model_dump()
    role_ids, preferred_role_id = sent.pop("role_ids"), sent.pop("preferred_role_id")
    created_employee = Employee(**sent)
    _settle_pay(created_employee, sent)
    db.add(created_employee)
    db.flush()
    record(db, account, "employee.created", created_employee.id, branch_id=employee.branch_id)
    _set_roles(db, account, created_employee, role_ids, employee.branch_id)
    created_employee.preferred_role_id = preferred_role_id
    _settle_preferences(created_employee, {"preferred_role_id": preferred_role_id})
    db.commit()
    return created_employee

def update_employee(db: Session, account: Account, employee_id: int, employee: EmployeeUpdate):
    searched_employee = get_employee(db, account, employee_id)
    update_data = {key: value for key, value in employee.model_dump(exclude_unset=True).items() if value is not None or key in CAN_BE_EMPTY}
    role_ids = update_data.pop("role_ids", None)

    new_branch_id = update_data.get("branch_id", searched_employee.branch_id)
    if new_branch_id != searched_employee.branch_id:
        if account.role != OWNER:
            raise forbidden()
        get_visible(db, account, Branch, new_branch_id)

    lock_branch(db, searched_employee.branch_id)
    lock_row(db, searched_employee)
    if new_branch_id != searched_employee.branch_id:
        if _upcoming_shifts(db, account, employee_id).first():
            raise CustomError(status_code=status.HTTP_409_CONFLICT, detail="The employee still has upcoming shifts in the current branch")
        _check_nothing_is_published(db, account, employee_id)
        # Roles belong to a branch
        searched_employee.roles.clear()
        db.flush()

    if update_data.get("is_active") is False and searched_employee.is_active:
        if _upcoming_shifts(db, account, employee_id).first():
            raise CustomError(status_code=status.HTTP_409_CONFLICT, detail="The employee still has upcoming shifts")
        _check_nothing_is_published(db, account, employee_id)
        if searched_employee.account:
            searched_employee.account.is_active = False
            end_sessions(searched_employee.account)

    for key, value in update_data.items():
        setattr(searched_employee, key, value)
    _settle_pay(searched_employee, update_data)
    roles_changed = role_ids is not None and _set_roles(db, account, searched_employee, role_ids, new_branch_id)
    _settle_preferences(searched_employee, update_data)
    if update_data or not roles_changed:
        record(db, account, "employee.updated", employee_id, fields=sorted(update_data))
    db.commit()
    return searched_employee

def set_bonuses(db: Session, account: Account, employee_id: int, bonuses: list[Bonus], prefer_days: bool = False):
    """All of them at once: what is not sent is deleted."""
    searched_employee = get_employee(db, account, employee_id)
    lock_branch(db, searched_employee.branch_id)
    lock_row(db, searched_employee)

    searched_employee.bonuses = [EmployeeBonus(**bonus.model_dump()) for bonus in bonuses]
    if prefer_days:
        searched_employee.preferred_days = sorted({*(searched_employee.preferred_days or []), *(day for bonus in bonuses for day in bonus.week_days or [])}) or None
    record(db, account, "employee.bonuses_updated", employee_id, **({"fields": ["preferred_days"]} if prefer_days else {}))
    db.commit()
    return searched_employee

def delete_employee(db: Session, account: Account, employee_id: int):
    searched_employee = get_employee(db, account, employee_id)
    lock_branch(db, searched_employee.branch_id)

    lost = db.query(Shift.id).filter(Shift.employee_id == employee_id).count()
    db.delete(searched_employee)
    forget_people(db, account, [employee_id])
    record(db, account, "employee.erased", employee_id, branch_id=searched_employee.branch_id, shifts_deleted=lost)
    db.commit()
    return searched_employee

def asign_employee_role(db: Session, account: Account, employee_id: int, role_id: int):
    searched_employee = get_employee(db, account, employee_id)
    searched_role = get_visible(db, account, Role, role_id)
    lock_branch(db, searched_employee.branch_id)
    lock_row(db, searched_employee)

    if searched_role in searched_employee.roles:
        raise CustomError(status_code=status.HTTP_409_CONFLICT, detail="Employee already has that role")
    _check_role(searched_role, searched_employee.branch_id)

    add_role(db, account, searched_employee, searched_role)
    commit_unique(db, "Employee already has that role")
    return searched_employee, searched_role

def remove_employee_role(db: Session, account: Account, employee_id: int, role_id: int):
    searched_employee = get_employee(db, account, employee_id)
    searched_role = get_visible(db, account, Role, role_id)
    lock_branch(db, searched_employee.branch_id)
    lock_row(db, searched_employee)

    if searched_role not in searched_employee.roles:
        raise CustomError(status_code=status.HTTP_404_NOT_FOUND, detail="The employee does not have that role")
    take_role_away(db, account, searched_employee, searched_role)
    db.commit()
