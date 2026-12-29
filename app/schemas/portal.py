from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel

from app.models.lock_reason import LockReason
from app.schemas.common import Language

class OwnShift(BaseModel):
    id: int
    date: date
    start_date_time: datetime
    end_date_time: datetime
    break_minutes: int
    area: str
    role: str
    branch: str

class PublishedWeek(BaseModel):
    week_start: date
    published_at: datetime  # UTC

    model_config = {"from_attributes": True}

class OwnAbsence(BaseModel):
    locked_date: date
    lock_reason: Optional[LockReason]

    model_config = {"from_attributes": True}

class PreferencesUpdate(BaseModel):
    email_notifications: Optional[bool] = None
    language: Optional[Language] = None

class NotificationOut(BaseModel):
    id: int
    kind: str
    data: dict
    created_at: datetime  # UTC
    read_at: Optional[datetime]  # UTC

    model_config = {"from_attributes": True}
