from datetime import date, datetime
from typing import Annotated, List, Literal, Optional

from fastapi import Path
from pydantic import BaseModel, Field

WeekStart = Annotated[date, Path(ge=date(2000, 1, 1), le=date(2100, 1, 1))]

class PublishRequest(BaseModel):
    revision: Annotated[str, Field(max_length=64)]  # the one of the week that was reviewed
    accept_issues: bool = False

class PublishedBy(BaseModel):
    email: str

    model_config = {"from_attributes": True}

class VersionOut(BaseModel):
    id: int
    number: int
    week_start: date
    is_current: bool
    published_at: datetime  # UTC
    published_by: Optional[PublishedBy]  # None if that account no longer exists
    changes: dict

    model_config = {"from_attributes": True}

class ShiftSummary(BaseModel):
    start_date_time: datetime
    end_date_time: datetime
    area: str
    role: Optional[str]
    break_minutes: int

class Change(BaseModel):
    employee_id: int
    name: str
    date: date
    kind: Literal["added", "changed", "removed"]
    before: Optional[ShiftSummary]
    after: Optional[ShiftSummary]

class Issue(BaseModel):
    level: Literal["error", "warning"]
    detail: str
    employee_id: Optional[int]
    name: Optional[str]
    shift_id: Optional[int]
    area: Optional[str]
    start: Optional[datetime]
    end: Optional[datetime]
    count: Optional[float]

class BelowContract(BaseModel):
    employee_id: int
    name: str
    hours: float
    contracted_hours: float
    days_off: int

class WeekOut(BaseModel):
    week_start: date
    revision: str
    published: Optional[VersionOut]
    shifts: int
    changes: List[Change]
    issues: List[Issue]
    below_contract: List[BelowContract]  # not an issue: it does not stop anything nor asks for anything

class PublishOut(BaseModel):
    version: VersionOut
    affected: int
    notified: int  # those who have access. The others must be told in another way

class RestoreOut(BaseModel):
    left_out: int

class PublishedShiftOut(BaseModel):
    employee_id: Optional[int]
    date: date
    start_date_time: datetime
    end_date_time: datetime
    break_minutes: int
    area_name: str
    role_name: str

    model_config = {"from_attributes": True}

class VersionDetail(BaseModel):
    version: VersionOut
    shifts: List[PublishedShiftOut]
    changes: List[Change]
