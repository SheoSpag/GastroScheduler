from datetime import date, datetime
from typing import Annotated, Optional

from pydantic import AfterValidator, BaseModel, Field
from pydantic_core import PydanticCustomError

from app.models.lock_reason import LockReason
from app.push import is_known_service, read_key
from app.schemas.common import Language


def _known_service(endpoint: str) -> str:
    if not is_known_service(endpoint):
        raise PydanticCustomError("push_service", "Notices cannot be sent to that browser")
    return endpoint

def _browser_key(text: str) -> str:
    try:
        read_key(text)
    except Exception:
        raise PydanticCustomError("push_key", "Notices cannot be sent to that browser") from None
    return text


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
    missed_minutes: Optional[int]  # of the shift that somebody else covered

    model_config = {"from_attributes": True}

class PreferencesUpdate(BaseModel):
    email_notifications: Optional[bool] = None
    language: Optional[Language] = None

class Device(BaseModel):
    endpoint: Annotated[str, Field(max_length=1000), AfterValidator(_known_service)]

class DeviceKeys(Device):
    public_key: Annotated[str, Field(max_length=100), AfterValidator(_browser_key)]
    secret: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{22}={0,2}$")]

class NotificationOut(BaseModel):
    id: int
    kind: str
    data: dict
    created_at: datetime  # UTC
    read_at: Optional[datetime]  # UTC

    model_config = {"from_attributes": True}
