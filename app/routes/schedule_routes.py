from fastapi import APIRouter, status

from app.auth.sessions import DB, CurrentAccount
from app.crud.schedule import generate_weekly_schedule as weekly_schedule_generate
from app.schemas.common import PathId
from app.schemas.schedule import ScheduleOut, ScheduleRequest

router = APIRouter()

@router.post("/generate", response_model=ScheduleOut, status_code=status.HTTP_201_CREATED)
def generate_weekly_schedule(branch_id: PathId, request: ScheduleRequest, account: CurrentAccount, db: DB):
    return weekly_schedule_generate(db, account, branch_id, request.week_start, request.replace_existing)
