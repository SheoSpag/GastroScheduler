from pydantic import BaseModel, Field
from typing import Optional
from datetime import time

class AreaBase(BaseModel):
    opening_time: time
    closing_time: time
    minimum_staff: int
    maximum_staff: int
    name: str
    branch_id: int
    
class AreaCreate(AreaBase):
    minimum_staff: int = Field(ge=0, le=1000)
    maximum_staff: int = Field(ge=1, le=1000)

class AreaUpdate(BaseModel):
    opening_time: Optional[time] = None
    closing_time: Optional[time] = None
    minimum_staff: Optional[int] = Field(default=None, ge=0, le=1000)
    maximum_staff: Optional[int] = Field(default=None, ge=1, le=1000)
    name: Optional[str] = None
    
class AreaOut(AreaBase):
    id: int 
    
    model_config = {"from_attributes": True}