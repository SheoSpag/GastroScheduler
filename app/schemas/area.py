from pydantic import BaseModel, Field
from typing import Optional
from datetime import time

from app.schemas.common import ClockTime, Id, Name

class AreaCreate(BaseModel):
    opening_time: ClockTime
    closing_time: ClockTime
    minimum_staff: int = Field(ge=0, le=1000)
    maximum_staff: int = Field(ge=1, le=1000)
    name: Name
    branch_id: Id

class AreaUpdate(BaseModel):
    opening_time: Optional[ClockTime] = None
    closing_time: Optional[ClockTime] = None
    minimum_staff: Optional[int] = Field(default=None, ge=0, le=1000)
    maximum_staff: Optional[int] = Field(default=None, ge=1, le=1000)
    name: Optional[Name] = None
    
# What is already saved must always be readable, so the input limits do not apply to the output.
class AreaOut(BaseModel):
    id: int 
    opening_time: time
    closing_time: time
    minimum_staff: int
    maximum_staff: int
    name: str
    branch_id: int
    
    model_config = {"from_attributes": True}
