from fastapi import APIRouter
from typing import List

from app.auth.sessions import DB, CurrentAccount
from app.crud import day_settings as settings
from app.schemas.common import PathId
from app.schemas.day_settings import SettingsOut, SettingsUpdate

router = APIRouter()

@router.get("/{week_day}", response_model=SettingsOut)
def get_one_day_settings(branch_id: PathId, week_day: PathId, account: CurrentAccount, db: DB):
    return settings.get_day_settings(db, account, branch_id, week_day)

@router.get("/", response_model=List[SettingsOut])
def get_branch_all_days_settings(branch_id: PathId, account: CurrentAccount, db: DB):
    return settings.get_all_branch_days_settings(db, account, branch_id)

@router.patch("/{week_day}", response_model=SettingsOut)
def update_day_settings(branch_id: PathId, week_day: PathId, day_settings: SettingsUpdate, account: CurrentAccount, db: DB):
    return settings.update_day_settings(db, account, branch_id, week_day, day_settings)
