from datetime import date, datetime
from typing import Annotated, List, Literal, Optional

from pydantic import BaseModel, Field, NaiveDatetime

from app.models.lock_reason import LockReason
from app.schemas.common import Id, Note

LocalMoment = Annotated[NaiveDatetime, Field(ge=datetime(2000, 1, 1), le=datetime(2100, 1, 1))]
Latitude, Longitude = Annotated[float, Field(ge=-90, le=90, allow_inf_nan=False)], Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)]

class Position(BaseModel):
    """Where the telephone says it is. It is compared with the branch and never saved."""
    latitude: Optional[Latitude] = None
    longitude: Optional[Longitude] = None
    accuracy: Annotated[float, Field(ge=0, le=1_000_000, allow_inf_nan=False)] = 1_000_000  # metres it may be off
    ask: bool = False  # it could not be known where they are: a manager will say

class ClockSettings(BaseModel):
    enabled: bool
    latitude: Optional[Latitude] = None
    longitude: Optional[Longitude] = None
    radius: Annotated[int, Field(ge=25, le=1000)] = 50
    networks: Annotated[List[Annotated[str, Field(max_length=60)]], Field(max_length=10)] = []

class ClockSettingsOut(BaseModel):
    enabled: bool
    latitude: Optional[float]
    longitude: Optional[float]
    radius: int
    networks: List[str]
    your_network: Optional[str]  # the one of whoever asks, if it can be used

MAX_BREAKS = 50

class BreakIn(BaseModel):
    started_at: LocalMoment
    ended_at: LocalMoment

class BreakOut(BaseModel):
    started_at: datetime
    ended_at: Optional[datetime]

class TimeEntryCreate(BaseModel):
    employee_id: Id
    started_at: LocalMoment
    ended_at: LocalMoment
    breaks: Annotated[List[BreakIn], Field(max_length=MAX_BREAKS)] = []
    note: Optional[Note] = None

class TimeEntryUpdate(BaseModel):
    version: int
    started_at: Optional[LocalMoment] = None
    ended_at: Optional[LocalMoment] = None
    breaks: Optional[Annotated[List[BreakIn], Field(max_length=MAX_BREAKS)]] = None
    note: Optional[Note] = None
    review: Optional[Literal["fine", "rejected"]] = None

class OwnTimeEntry(BaseModel):
    """In local time. The minutes are of work, without the breaks."""
    id: int
    employee_id: int
    date: date
    version: int
    is_running: bool
    started_at: datetime
    ended_at: Optional[datetime]
    breaks: List[BreakOut]
    minutes: Optional[int]
    break_minutes: int
    missing_break: bool
    planned_start: Optional[datetime]
    planned_end: Optional[datetime]
    start_proof: str
    end_proof: Optional[str]
    review: str

class TimeEntryOut(OwnTimeEntry):
    note: Optional[str]  # what a manager wrote for themselves

class Missed(BaseModel):
    employee_id: int
    date: date
    minutes: int
    lock_reason: Optional[LockReason]

class BranchTime(BaseModel):
    entries: List[TimeEntryOut]
    missed: List[Missed]
    waiting: int  # to be approved, of any date

class StartingShift(BaseModel):
    start_date_time: datetime
    end_date_time: datetime
    area: str
    role: str

class LastEntry(BaseModel):
    started_at: datetime
    ended_at: datetime

class OwnClock(BaseModel):
    enabled: bool
    by_location: bool
    by_network: bool
    now: datetime  # local
    entry: Optional[OwnTimeEntry]
    shift: Optional[StartingShift]
    is_early: bool = False  # they do work today, but later
    last: Optional[LastEntry] = None  # they have already left
    has_to_be_approved: bool = False  # what has just been finished
