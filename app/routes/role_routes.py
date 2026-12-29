from fastapi import APIRouter, status, Response
from typing import List

from app.auth.sessions import DB, CurrentAccount
from app.crud import role as roles
from app.schemas.common import Limit, PathId, Skip
from app.schemas.employee import EmployeeOut
from app.schemas.role import RoleCreate, RoleOut, RoleUpdate

router = APIRouter()

@router.get("/", response_model=List[RoleOut])
def get_roles(account: CurrentAccount, db: DB, skip: Skip = 0, limit: Limit = 100):
    return roles.get_roles(db, account, skip, limit) or Response(status_code=status.HTTP_204_NO_CONTENT)

@router.get("/{role_id}", response_model=RoleOut)
def get_role(role_id: PathId, account: CurrentAccount, db: DB):
    return roles.get_role(db, account, role_id)

@router.get("/{role_id}/employees", response_model=List[EmployeeOut])
def get_role_employees(role_id: PathId, account: CurrentAccount, db: DB, skip: Skip = 0, limit: Limit = 100):
    return roles.get_role_employees(db, account, role_id, skip, limit) or Response(status_code=status.HTTP_204_NO_CONTENT)

@router.post("/", response_model=RoleOut, status_code=status.HTTP_201_CREATED)
def create_role(role: RoleCreate, account: CurrentAccount, db: DB):
    return roles.create_role(db, account, role)

@router.patch("/{role_id}", response_model=RoleOut)
def update_role(role_id: PathId, role: RoleUpdate, account: CurrentAccount, db: DB):
    return roles.update_role(db, account, role_id, role)

@router.delete("/{role_id}", response_model=RoleOut)
def delete_role(role_id: PathId, account: CurrentAccount, db: DB):
    return roles.delete_role(db, account, role_id)
