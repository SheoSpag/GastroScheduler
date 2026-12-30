from pydantic import BaseModel, Field
from typing import Annotated, List, Literal, Optional

from app.schemas.common import Id, Name

Wage = Annotated[float, Field(ge=0, le=1_000_000_000, allow_inf_nan=False)]
MonthlyHours = Annotated[int, Field(ge=0, le=744)]

class EmployeeCreate(BaseModel):
    name: Name
    hourly_wage: Optional[Wage] = None
    monthly_hours: MonthlyHours
    branch_id: Id
    is_minor: bool = False

class EmployeeUpdate(BaseModel):
    name: Optional[Name] = None
    hourly_wage: Optional[Wage] = None
    monthly_hours: Optional[MonthlyHours] = None
    branch_id: Optional[Id] = None
    is_active: Optional[bool] = None
    is_minor: Optional[bool] = None

class EmployeeOut(BaseModel):
    id: int
    name: str
    hourly_wage: Optional[float]
    monthly_hours: int
    branch_id: int
    is_active: bool
    is_minor: bool
    
    model_config = {"from_attributes": True}

class BranchEmployeeOut(EmployeeOut):
    role_ids: List[int]
    access: Literal["none", "invited", "active", "disabled"]
    mail_failed: bool  # the last email to them could not be delivered
    login: Optional[str]
