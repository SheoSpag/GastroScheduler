from fastapi import APIRouter, Path, Response, status
from typing import Annotated, List, Optional

from app.auth.rate_limit import limit_covers
from app.auth.sessions import DB, CurrentAccount
from app.crud import cover as covers, shift as shifts
from app.crud.swap import swap_shifts
from app.schemas.common import Limit, PathId, Skip
from app.schemas.cover import CoverAsk, CoverOptions, CoverOut
from app.schemas.shift import ShiftCreate, ShiftOut, ShiftUpdate, SwapIn, SwapOut

router = APIRouter()

@router.get("/month/{month_number}/year/{year_number}/employee/{employee_id}", response_model=List[ShiftOut])
def get_employee_shifts_by_month_number(
    month_number: Annotated[int, Path(ge=1, le=12)], year_number: Annotated[int, Path(ge=1, le=9999)], employee_id: PathId, account: CurrentAccount, db: DB,
):
    return shifts.get_employee_shifts_by_month_number(db, account, month_number, year_number, employee_id) or Response(status_code=status.HTTP_204_NO_CONTENT)

@router.get("/{shift_id}", response_model=ShiftOut)
def get_shift(shift_id: PathId, account: CurrentAccount, db: DB):
    return shifts.get_shift(db, account, shift_id)

@router.get("/", response_model=List[ShiftOut])
def get_all_shifts(account: CurrentAccount, db: DB, skip: Skip = 0, limit: Limit = 100):
    return shifts.get_all_shifts(db, account, skip, limit) or Response(status_code=status.HTTP_204_NO_CONTENT)

@router.post("/", response_model=ShiftOut, status_code=status.HTTP_201_CREATED)
def create_shift(shift: ShiftCreate, account: CurrentAccount, db: DB):
    return shifts.create_shift(db, account, shift)

@router.patch("/{shift_id}", response_model=ShiftOut)
def update_shift(shift_id: PathId, shift: ShiftUpdate, account: CurrentAccount, db: DB):
    return shifts.update_shift(db, account, shift_id, shift)

@router.post("/{shift_id}/swap", response_model=SwapOut)
def swap(shift_id: PathId, swap: SwapIn, account: CurrentAccount, db: DB):
    """Each one takes the shift of the other. With `add_roles`, they also get the role that they lack for it."""
    return swap_shifts(db, account, shift_id, swap)

@router.get("/{shift_id}/cover", response_model=CoverOptions)
def get_cover(shift_id: PathId, account: CurrentAccount, db: DB):
    """Who could work it if its person does not come."""
    return covers.get_cover(db, account, shift_id)

@router.post("/{shift_id}/cover", response_model=Optional[CoverOut], status_code=status.HTTP_201_CREATED)
def ask_for_cover(shift_id: PathId, data: CoverAsk, account: CurrentAccount, db: DB):
    """Its person does not come: asks all of those at once whether they can."""
    limit_covers(account.company_id)
    return covers.ask_for_cover(db, account, shift_id, data.version, data.is_sick, data.employee_ids)

@router.delete("/{shift_id}/cover", response_model=CoverOptions)
def comes_after_all(shift_id: PathId, account: CurrentAccount, db: DB):
    """It was noted that its person did not come, and they do."""
    return covers.comes_after_all(db, account, shift_id)

@router.delete("/{shift_id}", response_model=ShiftOut)
def delete_shift(shift_id: PathId, account: CurrentAccount, db: DB):
    return shifts.delete_shift(db, account, shift_id)
