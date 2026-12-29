from fastapi import APIRouter, Query, status, Response
from typing import Annotated, List
from datetime import date

from app.auth.sessions import DB, CurrentAccount, CurrentOwner
from app.crud import branch as branches
from app.schemas.area import AreaOut
from app.schemas.branch import BranchCreate, BranchOut, BranchUpdate
from app.schemas.common import Limit, PathId, Skip
from app.schemas.employee import BranchEmployeeOut
from app.schemas.lock import LockOut
from app.schemas.role import RoleOut
from app.schemas.shift import ShiftOut

router = APIRouter()

@router.post("/", response_model=BranchOut, status_code=status.HTTP_201_CREATED)
def create_branch(branch: BranchCreate, owner: CurrentOwner, db: DB):
    return branches.create_branch(db, owner, branch)

@router.get("/", response_model=List[BranchOut])
def get_branches(account: CurrentAccount, db: DB, skip: Skip = 0, limit: Limit = 100):
    return branches.get_branches(db, account, skip, limit) or Response(status_code=status.HTTP_204_NO_CONTENT)

@router.get("/{branch_id}", response_model=BranchOut)
def get_branch(branch_id: PathId, account: CurrentAccount, db: DB):
    return branches.get_branch(db, account, branch_id)

@router.get("/{branch_id}/employees", response_model=List[BranchEmployeeOut])
def get_branch_employees(branch_id: PathId, account: CurrentAccount, db: DB, skip: Skip = 0, limit: Limit = 100):
    return branches.get_branch_employees(db, account, branch_id, skip, limit) or Response(status_code=status.HTTP_204_NO_CONTENT)

@router.get("/{branch_id}/locks", response_model=List[LockOut])
def get_branch_locks(branch_id: PathId, account: CurrentAccount, db: DB, skip: Skip = 0, limit: Limit = 100):
    return branches.get_branch_locks(db, account, branch_id, skip, limit) or Response(status_code=status.HTTP_204_NO_CONTENT)

@router.get("/{branch_id}/areas", response_model=List[AreaOut])
def get_branch_areas(branch_id: PathId, account: CurrentAccount, db: DB, skip: Skip = 0, limit: Limit = 100):
    return branches.get_branch_areas(db, account, branch_id, skip, limit) or Response(status_code=status.HTTP_204_NO_CONTENT)

@router.get("/{branch_id}/roles", response_model=List[RoleOut])
def get_branch_roles(branch_id: PathId, account: CurrentAccount, db: DB, skip: Skip = 0, limit: Limit = 100):
    return branches.get_branch_roles(db, account, branch_id, skip, limit)

@router.get("/{branch_id}/shifts", response_model=List[ShiftOut])
def get_branch_shifts(branch_id: PathId, first: Annotated[date, Query(alias="from")], last: Annotated[date, Query(alias="to")], account: CurrentAccount, db: DB):
    return branches.get_branch_shifts(db, account, branch_id, first, last)

@router.patch("/{branch_id}", response_model=BranchOut)
def update_branch(branch_id: PathId, branch: BranchUpdate, owner: CurrentOwner, db: DB):
    return branches.update_branch(db, owner, branch_id, branch)

@router.delete("/{branch_id}", response_model=BranchOut)
def delete_branch(branch_id: PathId, owner: CurrentOwner, db: DB):
    return branches.delete_branch(db, owner, branch_id)
