from datetime import date
from typing import Annotated, List, Optional

from pydantic import BaseModel, Field, model_validator
from pydantic_core import PydanticCustomError

from app.models.lock_reason import LockReason
from app.schemas.common import Id, Note


class Absence(BaseModel):
    lock_reason: Optional[LockReason] = LockReason.WISH
    note: Optional[Note] = None
    request_id: Optional[Id] = None  # only to put back one that came from a request
    # and what was noted when they did not come
    missed_minutes: Annotated[Optional[int], Field(ge=0, le=1440)] = None
    reason_before: Optional[LockReason] = None

class AbsenceDay(BaseModel):
    employee_id: Id
    date: date
    seen: Optional[Id] = None  # the absence that is there now, or null if there is none
    absence: Optional[Absence] = None  # null leaves the day free

class AbsencesUpdate(BaseModel):
    days: Annotated[List[AbsenceDay], Field(min_length=1, max_length=6200)]  # a month of the largest team
    seen_shifts: Annotated[List[Id], Field(max_length=6200)] = []  # those on the days that are blocked, which stay

    @model_validator(mode="after")
    def check(self):
        if len({(day.employee_id, day.date) for day in self.days}) != len(self.days):
            raise PydanticCustomError("repeated", "Each day and each area can be sent only once")
        return self

class AbsencesOut(BaseModel):
    undo: AbsencesUpdate  # sending it leaves everything as it was
