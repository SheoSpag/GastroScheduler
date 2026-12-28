from pydantic import BaseModel, Field
from typing import Optional

class EmployeeBase(BaseModel):
    name: str
    hourly_wage: float
    monthly_hours: int
    branch_id: int
    
class EmployeeCreate(EmployeeBase):
    hourly_wage: float = Field(ge=0)
    monthly_hours: int = Field(ge=0, le=744)

class EmployeeUpdate(BaseModel):
    name: Optional[str] = None
    hourly_wage: Optional[float] = Field(default=None, ge=0)
    monthly_hours: Optional[int] = Field(default=None, ge=0, le=744)
    branch_id: Optional[int] = None

class EmployeeOut(EmployeeBase):
    id: int
    
    model_config = {"from_attributes": True}