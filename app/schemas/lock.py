from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime, date  
from app.models.lock_reason import LockReason
from app.schemas.common import Id, Note

class LockCreate(BaseModel):
    note: Optional[Note] = None
    locked_date: date
    lock_reason: Optional[LockReason] = LockReason.WISH
    employee_id: Id

class LockUpdate(BaseModel):
    note: Optional[Note] = None
    locked_date: Optional[date] = None
    lock_reason: Optional[LockReason] = None
    
class LockOut(BaseModel):
    id: int
    created_date: Optional[datetime] = Field(validation_alias="created_at")
    note: Optional[str]
    locked_date: date
    lock_reason: Optional[LockReason]
    missed_minutes: Optional[int]
    employee_id: int
    
    model_config = {"from_attributes": True} 
