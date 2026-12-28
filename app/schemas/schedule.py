from pydantic import BaseModel, Field
from typing import List, Literal, Optional
from datetime import date

from app.schemas.shift import ShiftOut

class ScheduleRequest(BaseModel):
    week_start: Optional[date] = Field(default=None, ge=date(2000, 1, 1), le=date(2100, 1, 1))  # a Monday; defaults to next Monday
    replace_existing: bool = False

class EmployeeHours(BaseModel):
    employee_id: int
    name: str
    contracted_hours: float
    assigned_hours: float

class ScheduleOut(BaseModel):
    week_start: date
    status: Literal["optimal", "feasible"]
    shifts: List[ShiftOut]
    employees: List[EmployeeHours]
