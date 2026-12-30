from typing import List

from fastapi import APIRouter, status

from app.auth.rate_limit import limit_announcement
from app.auth.sessions import DB, CurrentAccount
from app.crud import announcement as announcements
from app.schemas.announcement import AnnouncementCreate, AnnouncementOut
from app.schemas.common import Limit, PathId, Skip

branch_router = APIRouter()
router = APIRouter()

@branch_router.get("/announcements", response_model=List[AnnouncementOut])
def get_announcements(branch_id: PathId, account: CurrentAccount, db: DB, skip: Skip = 0, limit: Limit = 100):
    return announcements.get_announcements(db, account, branch_id, skip, limit)

@branch_router.post("/announcements", response_model=AnnouncementOut, status_code=status.HTTP_201_CREATED)
def create_announcement(branch_id: PathId, data: AnnouncementCreate, account: CurrentAccount, db: DB):
    limit_announcement(account.company_id)
    return announcements.create_announcement(db, account, branch_id, data)

@router.delete("/{announcement_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_announcement(announcement_id: PathId, account: CurrentAccount, db: DB):
    announcements.delete_announcement(db, account, announcement_id)
