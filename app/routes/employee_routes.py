from fastapi import APIRouter, status, Response
from typing import List

from app.auth.sessions import DB, CurrentAccount
from app.crud import employee as employees
from app.schemas.common import Limit, PathId, Skip
from app.schemas.employee import EmployeeCreate, EmployeeOut, EmployeeUpdate
from app.schemas.employee_role import EmployeeRoleOut
from app.schemas.lock import LockOut
from app.schemas.role import RoleOut

router = APIRouter()

@router.get("/{employee_id}", response_model=EmployeeOut)
def get_employee(employee_id: PathId, account: CurrentAccount, db: DB):
    return employees.get_employee(db, account, employee_id)

@router.get("/", response_model=List[EmployeeOut])
def get_all_employees(account: CurrentAccount, db: DB, skip: Skip = 0, limit: Limit = 100):
    return employees.get_all_employees(db, account, skip, limit) or Response(status_code=status.HTTP_204_NO_CONTENT)

@router.get("/{employee_id}/lock", response_model=List[LockOut])
def get_employee_locks(employee_id: PathId, account: CurrentAccount, db: DB, skip: Skip = 0, limit: Limit = 100):
    return employees.get_employee_locks(db, account, employee_id, skip, limit) or Response(status_code=status.HTTP_204_NO_CONTENT)

@router.get("/{employee_id}/roles", response_model=List[RoleOut])
def get_employee_roles(employee_id: PathId, account: CurrentAccount, db: DB, skip: Skip = 0, limit: Limit = 100):
    return employees.get_employee_roles(db, account, employee_id, skip, limit) or Response(status_code=status.HTTP_204_NO_CONTENT)

@router.post("/", response_model=EmployeeOut, status_code=status.HTTP_201_CREATED)
def create_employee(employee: EmployeeCreate, account: CurrentAccount, db: DB):
    return employees.create_employee(db, account, employee)

@router.post("/{employee_id}/role/{role_id}", response_model=EmployeeRoleOut, status_code=status.HTTP_201_CREATED)
def asign_employee_role(employee_id: PathId, role_id: PathId, account: CurrentAccount, db: DB):
    employee, role = employees.asign_employee_role(db, account, employee_id, role_id)
    return EmployeeRoleOut(employee=employee, role=role)

@router.delete("/{employee_id}/role/{role_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_employee_role(employee_id: PathId, role_id: PathId, account: CurrentAccount, db: DB):
    employees.remove_employee_role(db, account, employee_id, role_id)

@router.patch("/{employee_id}", response_model=EmployeeOut)
def update_employee(employee_id: PathId, employee: EmployeeUpdate, account: CurrentAccount, db: DB):
    return employees.update_employee(db, account, employee_id, employee)

@router.delete("/{employee_id}", response_model=EmployeeOut)
def delete_employee(employee_id: PathId, account: CurrentAccount, db: DB):
    return employees.delete_employee(db, account, employee_id)
