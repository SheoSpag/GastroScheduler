from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.db.db import get_db
from app.schemas.schedule import ScheduleRequest, ScheduleOut
from app.crud.schedule import generate_weekly_schedule as weekly_schedule_generate

router = APIRouter()

@router.post("/generate", response_model=ScheduleOut, status_code=status.HTTP_201_CREATED)
def generate_weekly_schedule(branch_id: int, request: ScheduleRequest, db: Session = Depends(get_db)):
    return weekly_schedule_generate(db, branch_id, request.week_start, request.replace_existing)
