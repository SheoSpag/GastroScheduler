from pydantic import BaseModel, Field, NaiveDatetime
from typing import Annotated, Optional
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
    pass

class ShiftUpdate(BaseModel):
    start_date_time: Optional[LocalDateTime] = None
    end_date_time: Optional[LocalDateTime] = None
    role_id: Optional[Id] = None
    employee_id: Optional[Id] = None
    
class ShiftOut(ShiftBase):
    id: int
    # What is already saved must always be readable, so the input limits do not apply
    start_date_time: datetime
    end_date_time: datetime
    
    model_config = {"from_attributes": True}
    
