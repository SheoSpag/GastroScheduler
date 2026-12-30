from pydantic import BaseModel
from datetime import time
from typing import Optional

from app.schemas.common import ClockTime, Intensity

class SettingsUpdate(BaseModel):
    morning_intensity: Optional[Intensity] = None
    afternoon_intensity: Optional[Intensity] = None
    evening_intensity: Optional[Intensity] = None 
    opening: Optional[ClockTime] = None 
    closing: Optional[ClockTime] = None 
    is_closed: Optional[bool] = None
    
class SettingsOut(BaseModel):
    week_day: int
    morning_intensity: int 
    afternoon_intensity: int 
    evening_intensity: int 
    opening: time
    closing: time
    is_closed: bool
    level: Optional[int]  # 1 quiet, 2 normal, 3 busy
    branch_id: int
    
    model_config = {"from_attributes": True}
