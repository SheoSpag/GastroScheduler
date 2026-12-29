from datetime import date

from fastapi import status
from sqlalchemy.orm import Session

from app.auth.scope import forbidden, get_visible, lock_branch, lock_row, visible
from app.db.errors import commit_unique
from app.exceptions.customError import CustomError
from app.models import Account, Branch, Employee, Lock, Role, Shift
from app.models.account import OWNER
from app.schemas.employee import EmployeeCreate, EmployeeUpdate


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

def _upcoming_shifts(db: Session, employee_id: int):
    return db.query(Shift.id).filter(Shift.employee_id == employee_id, Shift.date >= date.today())

def create_employee(db: Session, account: Account, employee: EmployeeCreate):
    get_visible(db, account, Branch, employee.branch_id)

    created_employee = Employee(**employee.model_dump())
    db.add(created_employee)
    db.commit()
    return created_employee

def update_employee(db: Session, account: Account, employee_id: int, employee: EmployeeUpdate):
    searched_employee = get_employee(db, account, employee_id)
    # Only the wage can be cleared with null
    update_data = {key: value for key, value in employee.model_dump(exclude_unset=True).items() if value is not None or key == "hourly_wage"}

    new_branch_id = update_data.get("branch_id", searched_employee.branch_id)
    if new_branch_id != searched_employee.branch_id:
        if account.role != OWNER:
            raise forbidden()
        get_visible(db, account, Branch, new_branch_id)

    lock_branch(db, searched_employee.branch_id)
    lock_row(db, searched_employee)
    if new_branch_id != searched_employee.branch_id:
        if _upcoming_shifts(db, employee_id).first():
            raise CustomError(status_code=status.HTTP_409_CONFLICT, detail="The employee still has upcoming shifts in the current branch")
        # Roles belong to a branch
        searched_employee.roles.clear()

    for key, value in update_data.items():
        setattr(searched_employee, key, value)
    db.commit()
    return searched_employee

def delete_employee(db: Session, account: Account, employee_id: int):
    searched_employee = get_employee(db, account, employee_id)
    lock_branch(db, searched_employee.branch_id)

    db.delete(searched_employee)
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
    commit_unique(db, "Employee already has that role")
    return searched_employee, searched_role

def remove_employee_role(db: Session, account: Account, employee_id: int, role_id: int):
    searched_employee = get_employee(db, account, employee_id)
    searched_role = get_visible(db, account, Role, role_id)
    lock_branch(db, searched_employee.branch_id)
    lock_row(db, searched_employee)

    if searched_role not in searched_employee.roles:
        raise CustomError(status_code=status.HTTP_404_NOT_FOUND, detail="The employee does not have that role")
    if _upcoming_shifts(db, employee_id).filter(Shift.role_id == role_id).first():
        raise CustomError(status_code=status.HTTP_409_CONFLICT, detail="The employee still has upcoming shifts with that role")

    searched_employee.roles.remove(searched_role)
    db.commit()
