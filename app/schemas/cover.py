from datetime import date, datetime
from typing import Annotated, List, Literal, Optional

from pydantic import BaseModel, Field

from app.schemas.common import Id

class CoverAsk(BaseModel):
    version: int  # of the shift that was seen
    is_sick: bool  # otherwise, for another reason
    employee_ids: Annotated[List[Id], Field(max_length=200)]  # nobody: it is only noted that they do not come

class CoverConfirm(BaseModel):
    employee_id: Id

class CoverCancel(BaseModel):
    comes_after_all: bool = False  # whoever was away: that day is free again

class Candidate(BaseModel):
    employee_id: int
    name: str
    can_be_told: bool  # they use the application. The others have to be called
    week_hours: float  # with this shift
    contracted_hours: float
    warning: Optional[str]

class CannotCover(BaseModel):
    employee_id: int
    name: str
    detail: str

class CoverAnswerOut(BaseModel):
    employee_id: int
    name: str
    answer: Optional[Literal["yes", "no"]]
    answered_at: Optional[datetime]  # UTC
    was_told: bool

class CoverOut(BaseModel):
    id: int
    status: Literal["open", "filled", "cancelled"]
    date: date
    start_date_time: datetime
    end_date_time: datetime
    area_name: str
    role_name: str
    created_at: datetime  # UTC
    shift_id: Optional[int]
    absent_id: Optional[int]
    absent_name: Optional[str]
    covered_by_id: Optional[int]
    covered_by_name: Optional[str]
    answers: List[CoverAnswerOut]

class ShiftToCover(BaseModel):
    id: int
    version: int
    date: date
    start_date_time: datetime
    end_date_time: datetime
    area_name: str
    role_name: str
    employee_name: str

class CoverOptions(BaseModel):
    shift: ShiftToCover
    is_published: bool  # before that nobody knows about the shift
    noted: Optional[Literal["sick", "other"]]  # it is already known that they do not come
    request: Optional[CoverOut]  # the one that is open
    candidates: List[Candidate]
    others: List[CannotCover]

class OwnCover(BaseModel):
    """Without who is missing, nor why."""
    id: int
    status: Literal["open", "confirmed", "closed"]
    date: date
    start_date_time: datetime
    end_date_time: datetime
    area: str
    role: str
    branch: str
    answer: Optional[Literal["yes", "no"]]

class CoverReply(BaseModel):
    answer: Literal["yes", "no"]
