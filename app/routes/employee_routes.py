from fastapi import APIRouter, status, Response
from typing import List

from app.auth.jwt_auth import create_invitation_token
from app.auth.rate_limit import limit_invitation
from app.auth.sessions import DB, CurrentAccount
from app.config import settings
from app.crud import account as accounts, employee as employees
from app.crud.export import export_employee as export
from app.schemas.account import InvitedEmployee, InviteEmployee
from app.schemas.common import Limit, PathId, Skip
from app.schemas.employee import BonusesUpdate, BranchEmployeeOut, EmployeeCreate, EmployeeOut, EmployeeUpdate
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

@router.put("/{employee_id}/bonuses", response_model=BranchEmployeeOut)
def set_employee_bonuses(employee_id: PathId, data: BonusesUpdate, account: CurrentAccount, db: DB):
    return employees.set_bonuses(db, account, employee_id, data.bonuses, data.prefer_days)

@router.delete("/{employee_id}", response_model=EmployeeOut)
def delete_employee(employee_id: PathId, account: CurrentAccount, db: DB):
    return employees.delete_employee(db, account, employee_id)

@router.post("/{employee_id}/invite", response_model=InvitedEmployee)
def invite_employee(employee_id: PathId, data: InviteEmployee, account: CurrentAccount, db: DB):
    limit_invitation(account.company_id, data.email)
    invited, sent = accounts.invite_employee(db, account, employee_id, data.email, data.language)
    link = None if sent else f"{settings.public_base_url}/#/invitacion?token={create_invitation_token(invited, by='link')}"
    return InvitedEmployee(login=invited.email, sent=sent, link=link)

@router.delete("/{employee_id}/access", status_code=status.HTTP_204_NO_CONTENT)
def remove_employee_access(employee_id: PathId, account: CurrentAccount, db: DB):
    accounts.remove_employee_access(db, account, employee_id)

@router.get("/{employee_id}/export")
def export_employee(employee_id: PathId, account: CurrentAccount, db: DB):
    """What is kept about one person, for when they ask for it."""
    return export(db, account, employees.get_employee(db, account, employee_id))
