from fastapi import status
from sqlalchemy.orm import Session

from app.auth.scope import forbidden, get_visible, lock_branch, lock_row, visible
from app.crud.account import end_sessions
from app.crud.audit import record
from app.crud.limits import MAX_EMPLOYEES, check_room
from app.db.errors import commit_unique
from app.exceptions.customError import CustomError
from app.models import Account, Branch, Employee, EmployeeBonus, Lock, PublishedShift, Role, ScheduleVersion, Shift
from app.models.account import OWNER
from app.schemas.employee import Bonus, EmployeeCreate, EmployeeUpdate
from app.utils.clock import now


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

def create_employee(db: Session, account: Account, employee: EmployeeCreate):
    get_visible(db, account, Branch, employee.branch_id)
    check_room(db, Employee, Employee.branch_id == employee.branch_id, MAX_EMPLOYEES)

    created_employee = Employee(**employee.model_dump())
    _settle_pay(created_employee, employee.model_dump())
    db.add(created_employee)
    db.flush()
    record(db, account, "employee.created", created_employee.id, branch_id=employee.branch_id)
    db.commit()
    return created_employee

def update_employee(db: Session, account: Account, employee_id: int, employee: EmployeeUpdate):
    searched_employee = get_employee(db, account, employee_id)
    # Only the amounts can be cleared with null
    update_data = {key: value for key, value in employee.model_dump(exclude_unset=True).items() if value is not None or key in ("hourly_wage", "monthly_salary")}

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
    record(db, account, "employee.updated", employee_id, fields=sorted(update_data))
    db.commit()
    return searched_employee

def set_bonuses(db: Session, account: Account, employee_id: int, bonuses: list[Bonus]):
    """All of them at once: what is not sent is deleted."""
    searched_employee = get_employee(db, account, employee_id)
    lock_branch(db, searched_employee.branch_id)
    lock_row(db, searched_employee)

    searched_employee.bonuses = [EmployeeBonus(**bonus.model_dump()) for bonus in bonuses]
    record(db, account, "employee.bonuses_updated", employee_id)
    db.commit()
    return searched_employee

def delete_employee(db: Session, account: Account, employee_id: int):
    searched_employee = get_employee(db, account, employee_id)
    lock_branch(db, searched_employee.branch_id)

    lost = db.query(Shift.id).filter(Shift.employee_id == employee_id).count()
    db.delete(searched_employee)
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
    if searched_role.area.branch_id != searched_employee.branch_id:
        raise CustomError(status_code=status.HTTP_409_CONFLICT, detail="The role must belong to the same branch as the employee")

    searched_employee.roles.append(searched_role)
    record(db, account, "employee.role_added", employee_id, role_id=role_id)
    commit_unique(db, "Employee already has that role")
    return searched_employee, searched_role

def remove_employee_role(db: Session, account: Account, employee_id: int, role_id: int):
    searched_employee = get_employee(db, account, employee_id)
    searched_role = get_visible(db, account, Role, role_id)
    lock_branch(db, searched_employee.branch_id)
    lock_row(db, searched_employee)

    if searched_role not in searched_employee.roles:
        raise CustomError(status_code=status.HTTP_404_NOT_FOUND, detail="The employee does not have that role")
    if _upcoming_shifts(db, account, employee_id).filter(Shift.role_id == role_id).first():
        raise CustomError(status_code=status.HTTP_409_CONFLICT, detail="The employee still has upcoming shifts with that role")

    searched_employee.roles.remove(searched_role)
    record(db, account, "employee.role_removed", employee_id, role_id=role_id)
    db.commit()
