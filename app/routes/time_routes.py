from fastapi import APIRouter

from app.auth.sessions import DB, CurrentAccount
from app.crud import clock as clocks
from app.schemas.clock import TimeEntryOut, TimeEntryUpdate
from app.schemas.common import PathId

router = APIRouter()

@router.patch("/{entry_id}", response_model=TimeEntryOut)
def update_time(entry_id: PathId, data: TimeEntryUpdate, account: CurrentAccount, db: DB):
    """Corrects, approves or rejects what somebody marked."""
    return clocks.update_time(db, account, entry_id, data)
