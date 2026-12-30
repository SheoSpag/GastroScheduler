from datetime import date, datetime
from typing import List, Literal, Optional

from pydantic import BaseModel

from app.schemas.common import Note
from app.schemas.shift import ShiftOut

Status = Literal["pending", "approved", "rejected", "cancelled"]

class RequestCreate(BaseModel):
    kind: Literal["vacation", "unavailable"]
    first_date: date
    last_date: date
    note: Optional[Note] = None

class RequestAnswer(BaseModel):
    answer: Optional[Note] = None
    seen: Optional[Literal["pending", "approved"]] = None  # as whoever answers saw it: nobody undoes an answer without knowing that there is one

class RequestOut(BaseModel):
    id: int
    kind: str
    first_date: date
    last_date: date
    note: Optional[str]
    status: Status
    answer: Optional[str]
    created_at: datetime  # UTC
    decided_at: Optional[datetime]  # UTC

    model_config = {"from_attributes": True}

class Person(BaseModel):
    id: int
    name: str

    model_config = {"from_attributes": True}

class BranchRequestOut(RequestOut):
    employee: Person

class AnsweredRequest(BaseModel):
    request: BranchRequestOut
    shifts: List[ShiftOut]  # those that person still has on the days that were approved
