from fastapi import APIRouter

from app.auth.sessions import DB, CurrentAccount
from app.crud import cover as covers
from app.schemas.common import PathId
from app.schemas.cover import CoverCancel, CoverConfirm, CoverOut

router = APIRouter()

@router.post("/{cover_id}/confirm", response_model=CoverOut)
def confirm_cover(cover_id: PathId, data: CoverConfirm, account: CurrentAccount, db: DB):
    """The shift is of that person from now on, and the others are told that they need not come."""
    return covers.confirm_cover(db, account, cover_id, data.employee_id)

@router.post("/{cover_id}/cancel", response_model=CoverOut)
def cancel_cover(cover_id: PathId, data: CoverCancel, account: CurrentAccount, db: DB):
    return covers.cancel_cover(db, account, cover_id, data.comes_after_all)
