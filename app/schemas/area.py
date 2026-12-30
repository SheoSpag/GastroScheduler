from pydantic import BaseModel, Field
from typing import Annotated, List, Optional
from datetime import time

from app.schemas.common import ClockTime, Emoji, Id, Name

class Peak(BaseModel):
    week_day: int = Field(ge=0, le=6)
    start_time: ClockTime
    end_time: ClockTime
    minimum_staff: int = Field(ge=0, le=1000)

    model_config = {"from_attributes": True}

Peaks = Annotated[List[Peak], Field(max_length=200)]

class PeaksUpdate(BaseModel):
    peaks: Peaks

class AreaCreate(BaseModel):
    opening_time: ClockTime
    closing_time: ClockTime
    minimum_staff: int = Field(ge=0, le=1000)
    maximum_staff: int = Field(ge=1, le=1000)
    name: Name
    emoji: Optional[Emoji] = None
    branch_id: Id

class AreaUpdate(BaseModel):
    opening_time: Optional[ClockTime] = None
    closing_time: Optional[ClockTime] = None
    minimum_staff: Optional[int] = Field(default=None, ge=0, le=1000)
    maximum_staff: Optional[int] = Field(default=None, ge=1, le=1000)
    name: Optional[Name] = None
    emoji: Optional[Emoji] = None
    
# What is already saved must always be readable, so the input limits do not apply to the output.
class AreaOut(BaseModel):
    id: int 
    opening_time: time
    closing_time: time
    minimum_staff: int
    maximum_staff: int
    name: str
    emoji: Optional[str]
    branch_id: int
    peaks: List[Peak]
    
    model_config = {"from_attributes": True}
