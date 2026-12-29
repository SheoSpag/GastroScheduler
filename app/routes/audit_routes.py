from typing import List

from fastapi import APIRouter

from app.auth.sessions import DB, CurrentOwner
from app.crud.audit import get_audit as read_audit
from app.schemas.audit import AuditOut
from app.schemas.common import Limit, Skip

router = APIRouter()

@router.get("/", response_model=List[AuditOut])
def get_audit(owner: CurrentOwner, db: DB, skip: Skip = 0, limit: Limit = 100):
    return read_audit(db, owner, skip, limit)
