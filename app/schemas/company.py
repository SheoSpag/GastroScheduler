from datetime import date
from typing import Annotated, Literal, Optional

from pydantic import BaseModel, Field

from app.schemas.common import Currency, Name, TimeZone

class CompanyUpdate(BaseModel):
    name: Name

class CompanyOut(BaseModel):
    id: int
    name: str
    
    model_config = {"from_attributes": True}

class CompanySettings(BaseModel):
    time_zone: str
    currency: str
    min_shift_minutes: int
    max_shift_minutes: int
    min_rest_minutes: int
    max_days_per_week: int
    max_week_minutes: int
    notice_days: int
    breaks_paid: bool
    retention_months: Optional[int]
    subscription: Literal["none", "trial", "active", "past_due", "canceled"]
    paid_until: Optional[date]

    model_config = {"from_attributes": True}

# The ranges are the same as in the database (app/models/company.py).
class CompanySettingsUpdate(BaseModel):
    time_zone: Optional[TimeZone] = None
    currency: Optional[Currency] = None
    min_shift_minutes: Optional[Annotated[int, Field(ge=60, le=600, multiple_of=30)]] = None
    max_shift_minutes: Optional[Annotated[int, Field(ge=60, le=600, multiple_of=30)]] = None
    min_rest_minutes: Optional[Annotated[int, Field(ge=660, le=1440, multiple_of=30)]] = None
    max_days_per_week: Optional[Annotated[int, Field(ge=1, le=6)]] = None
    max_week_minutes: Optional[Annotated[int, Field(ge=60, le=3600, multiple_of=30)]] = None
    notice_days: Optional[Annotated[int, Field(ge=0, le=28)]] = None
    breaks_paid: Optional[bool] = None
    retention_months: Optional[Annotated[int, Field(ge=6, le=120)]] = None  # null keeps everything
