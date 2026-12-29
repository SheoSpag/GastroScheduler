from pydantic import BaseModel, Field
from typing import Annotated, List, Optional

from app.schemas.common import Id, Name

Wage = Annotated[float, Field(ge=0, le=1_000_000_000, allow_inf_nan=False)]
MonthlyHours = Annotated[int, Field(ge=0, le=744)]

class EmployeeCreate(BaseModel):
    name: Name
    hourly_wage: Optional[Wage] = None
    monthly_hours: MonthlyHours
    branch_id: Id

class EmployeeUpdate(BaseModel):
    name: Optional[Name] = None
    hourly_wage: Optional[Wage] = None
    monthly_hours: Optional[MonthlyHours] = None
    branch_id: Optional[Id] = None

class EmployeeOut(BaseModel):
    id: int
    name: str
    hourly_wage: Optional[float]
    monthly_hours: int
    branch_id: int
    
    model_config = {"from_attributes": True}

class BranchEmployeeOut(EmployeeOut):
    role_ids: List[int]
