from fastapi import APIRouter, Query, Request, status, Response
from typing import Annotated, List, Optional
from datetime import date

from app.auth.rate_limit import client_address
from app.auth.sessions import DB, CurrentAccount, CurrentOwner
from app.crud import absence as absences
from app.crud import branch as branches
from app.crud import clock as clocks
from app.crud import cover as covers
from app.crud import demand as demands
from app.crud import news
from app.schemas.absence import AbsencesOut, AbsencesUpdate
from app.schemas.area import AreaOut
from app.schemas.branch import BranchBase, BranchCreate, BranchNews, BranchOut, BranchUpdate
from app.schemas.clock import BranchTime, ClockSettings, ClockSettingsOut, TimeEntryCreate, TimeEntryOut
from app.schemas.common import Limit, PathId, Skip
from app.schemas.cover import CoverOut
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

@router.get("/{branch_id}/clock", response_model=ClockSettingsOut)
def get_clock(branch_id: PathId, request: Request, account: CurrentAccount, db: DB):
    return clocks.get_clock(db, account, branch_id, client_address(request))

@router.put("/{branch_id}/clock", response_model=ClockSettingsOut)
def update_clock(branch_id: PathId, data: ClockSettings, request: Request, account: CurrentAccount, db: DB):
    """Whether people mark when they arrive, and how it is known that they are there."""
    return clocks.update_clock(db, account, branch_id, data, client_address(request))

@router.get("/{branch_id}/time", response_model=BranchTime)
def get_branch_time(branch_id: PathId, first: Annotated[date, Query(alias="from")], last: Annotated[date, Query(alias="to")], account: CurrentAccount, db: DB, open_only: bool = False):
    """`open_only`: just what waits for an answer and what has not ended."""
    return clocks.get_branch_time(db, account, branch_id, first, last, open_only)

@router.post("/{branch_id}/time", response_model=TimeEntryOut, status_code=status.HTTP_201_CREATED)
def create_time(branch_id: PathId, data: TimeEntryCreate, account: CurrentAccount, db: DB):
    """The hours of somebody who did not mark them."""
    return clocks.create_time(db, account, branch_id, data)

@router.get("/{branch_id}/news", response_model=BranchNews)
def get_branch_news(branch_id: PathId, week_start: date, account: CurrentAccount, db: DB):
    """What waits for an answer, and whether that week and the next one are published."""
    return news.get_branch_news(db, account, branch_id, week_start)

@router.get("/{branch_id}/covers", response_model=List[CoverOut])
def get_covers(branch_id: PathId, account: CurrentAccount, db: DB):
    return covers.get_covers(db, account, branch_id)

@router.patch("/{branch_id}", response_model=BranchOut)
def update_branch(branch_id: PathId, branch: BranchUpdate, owner: CurrentOwner, db: DB):
    return branches.update_branch(db, owner, branch_id, branch)

@router.delete("/{branch_id}", response_model=BranchOut)
def delete_branch(branch_id: PathId, owner: CurrentOwner, db: DB):
    return branches.delete_branch(db, owner, branch_id)
