from typing import List, Optional

from fastapi import APIRouter

from app.auth.sessions import DB, CurrentAccount
from app.crud import request as requests
from app.schemas.common import Limit, PathId, Skip
from app.schemas.request import AnsweredRequest, BranchRequestOut, RequestAnswer, Status

branch_router = APIRouter()
router = APIRouter()

@branch_router.get("/requests", response_model=List[BranchRequestOut])
def get_branch_requests(branch_id: PathId, account: CurrentAccount, db: DB, status: Optional[Status] = None, skip: Skip = 0, limit: Limit = 100):
    return requests.get_branch_requests(db, account, branch_id, status, skip, limit)

@router.post("/{request_id}/approve", response_model=AnsweredRequest)
def approve_request(request_id: PathId, data: RequestAnswer, account: CurrentAccount, db: DB):
    return requests.approve(db, account, request_id, data.answer)

@router.post("/{request_id}/reject", response_model=AnsweredRequest)
def reject_request(request_id: PathId, data: RequestAnswer, account: CurrentAccount, db: DB):
    return requests.reject(db, account, request_id, data.answer, data.seen)
