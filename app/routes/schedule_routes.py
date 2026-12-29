from typing import List

from fastapi import APIRouter, status

from app.auth.sessions import DB, CurrentAccount
from app.auth.rate_limit import limit_generation
from app.crud import publication as publications
from app.crud.schedule import generate_weekly_schedule as weekly_schedule_generate
from app.schemas.common import PathId
from app.schemas.publication import PublishOut, PublishRequest, RestoreOut, VersionDetail, VersionOut, WeekOut, WeekStart
from app.schemas.schedule import ScheduleOut, ScheduleRequest

router = APIRouter()
version_router = APIRouter()

@router.post("/generate", response_model=ScheduleOut, status_code=status.HTTP_201_CREATED)
def generate_weekly_schedule(branch_id: PathId, request: ScheduleRequest, account: CurrentAccount, db: DB):
    limit_generation(account.company_id)
    return weekly_schedule_generate(db, account, branch_id, request.week_start, request.replace_existing)

@router.get("/{week_start}", response_model=WeekOut)
def get_week(branch_id: PathId, week_start: WeekStart, account: CurrentAccount, db: DB):
    """How the week is compared with what was published: what changed and what should be looked at."""
    return publications.get_week(db, account, branch_id, week_start)

@router.post("/{week_start}/publish", response_model=PublishOut, status_code=status.HTTP_201_CREATED)
def publish_week(branch_id: PathId, week_start: WeekStart, data: PublishRequest, account: CurrentAccount, db: DB):
    return publications.publish(db, account, branch_id, week_start, data.revision, data.accept_issues)

@router.post("/{week_start}/restore", response_model=RestoreOut)
def restore_week(branch_id: PathId, week_start: WeekStart, account: CurrentAccount, db: DB):
    return publications.restore(db, account, branch_id, week_start)

@router.get("/{week_start}/versions", response_model=List[VersionOut])
def get_versions(branch_id: PathId, week_start: WeekStart, account: CurrentAccount, db: DB):
    return publications.get_versions(db, account, branch_id, week_start)

@version_router.get("/{version_id}", response_model=VersionDetail)
def get_version(version_id: PathId, account: CurrentAccount, db: DB):
    return publications.get_version(db, account, version_id)
