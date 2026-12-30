from pydantic import BaseModel, Field, NaiveDatetime
from typing import Annotated, List, Optional
from datetime import date, datetime

from app.schemas.common import Id

# Local time of the branch, without a UTC offset
LocalDateTime = Annotated[NaiveDatetime, Field(ge=datetime(2000, 1, 1), le=datetime(2100, 1, 1))]

class ShiftBase(BaseModel):
    start_date_time: LocalDateTime
    end_date_time: LocalDateTime
    date: date
    role_id: Id
    employee_id: Id
    
class ShiftCreate(ShiftBase):
    is_pinned: bool = False

class ShiftUpdate(BaseModel):
    start_date_time: Optional[LocalDateTime] = None
    end_date_time: Optional[LocalDateTime] = None
    role_id: Optional[Id] = None
    employee_id: Optional[Id] = None
    is_pinned: Optional[bool] = None
    version: Optional[int] = None  # the one that was seen: if someone has saved another since then, it is a 409
    
class EmployeeRole(BaseModel):
    employee_id: Id
    role_id: Id

class SwapIn(BaseModel):
    """The versions are the ones that were seen, as when a shift is saved."""
    version: int
    other_id: Id
    other_version: int
    # Whoever swaps two shifts wants to keep them so. Undoing it sends what they were.
    is_pinned: bool = True
    other_is_pinned: bool = True
    add_roles: Annotated[List[EmployeeRole], Field(max_length=2)] = []  # they stay with that person
    remove_roles: Annotated[List[EmployeeRole], Field(max_length=2)] = []  # those that the swap being undone had added

class ShiftOut(ShiftBase):
    id: int
    # What is already saved must always be readable, so the input limits do not apply
    start_date_time: datetime
    end_date_time: datetime
    is_pinned: bool
    version: int
    
    model_config = {"from_attributes": True}

class SwapOut(BaseModel):
    shift: ShiftOut
    other: ShiftOut
    added_roles: List[EmployeeRole]
