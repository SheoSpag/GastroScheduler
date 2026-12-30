from fastapi import APIRouter, Query, status, Response
from typing import Annotated, List, Optional
from datetime import date

from app.auth.sessions import DB, CurrentAccount, CurrentOwner
from app.crud import absence as absences
from app.crud import branch as branches
from app.crud import demand as demands
from app.schemas.absence import AbsencesOut, AbsencesUpdate
from app.schemas.area import AreaOut
from app.schemas.branch import BranchBase, BranchCreate, BranchOut, BranchUpdate
from app.schemas.common import Limit, PathId, Skip
from app.schemas.demand import AreaProposal, DemandUpdate, ProposalRequest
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

@router.get("/{branch_id}/base", response_model=BranchBase)
def get_branch_base(branch_id: PathId, since: date, account: CurrentAccount, db: DB):
    return branches.get_branch_base(db, account, branch_id, since)

@router.get("/{branch_id}/employees", response_model=List[BranchEmployeeOut])
def get_branch_employees(branch_id: PathId, account: CurrentAccount, db: DB, skip: Skip = 0, limit: Limit = 100):
    return branches.get_branch_employees(db, account, branch_id, skip, limit) or Response(status_code=status.HTTP_204_NO_CONTENT)

@router.get("/{branch_id}/locks", response_model=List[LockOut])
def get_branch_locks(
    branch_id: PathId, account: CurrentAccount, db: DB, first: Annotated[Optional[date], Query(alias="from")] = None,
    last: Annotated[Optional[date], Query(alias="to")] = None, skip: Skip = 0, limit: Limit = 100,
):
    return branches.get_branch_locks(db, account, branch_id, first, last, skip, limit) or Response(status_code=status.HTTP_204_NO_CONTENT)

@router.get("/{branch_id}/areas", response_model=List[AreaOut])
def get_branch_areas(branch_id: PathId, account: CurrentAccount, db: DB, skip: Skip = 0, limit: Limit = 100):
    return branches.get_branch_areas(db, account, branch_id, skip, limit) or Response(status_code=status.HTTP_204_NO_CONTENT)

@router.get("/{branch_id}/roles", response_model=List[RoleOut])
def get_branch_roles(branch_id: PathId, account: CurrentAccount, db: DB, skip: Skip = 0, limit: Limit = 100):
    return branches.get_branch_roles(db, account, branch_id, skip, limit)

@router.get("/{branch_id}/shifts", response_model=List[ShiftOut])
def get_branch_shifts(branch_id: PathId, first: Annotated[date, Query(alias="from")], last: Annotated[date, Query(alias="to")], account: CurrentAccount, db: DB):
    return branches.get_branch_shifts(db, account, branch_id, first, last)

@router.post("/{branch_id}/demand/proposal", response_model=List[AreaProposal])
def propose_demand(branch_id: PathId, request: ProposalRequest, account: CurrentAccount, db: DB):
    """How many people each area could need on those days. It does not save anything."""
    return demands.propose(db, account, branch_id, request.days)

@router.put("/{branch_id}/demand", response_model=List[AreaOut])
def set_demand(branch_id: PathId, demand: DemandUpdate, account: CurrentAccount, db: DB):
    return demands.set_demand(db, account, branch_id, demand)

@router.put("/{branch_id}/absences", response_model=AbsencesOut)
def set_absences(branch_id: PathId, update: AbsencesUpdate, account: CurrentAccount, db: DB):
    """Blocks, changes and frees many days in one operation."""
    return absences.set_absences(db, account, branch_id, update)

@router.patch("/{branch_id}", response_model=BranchOut)
def update_branch(branch_id: PathId, branch: BranchUpdate, owner: CurrentOwner, db: DB):
    return branches.update_branch(db, owner, branch_id, branch)

@router.delete("/{branch_id}", response_model=BranchOut)
def delete_branch(branch_id: PathId, owner: CurrentOwner, db: DB):
    return branches.delete_branch(db, owner, branch_id)
