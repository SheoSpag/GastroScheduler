from datetime import date, time

from pydantic import AfterValidator, BaseModel, Field, model_validator
from pydantic_core import PydanticCustomError
from typing import Annotated, List, Literal, Optional

from app.schemas.common import ClockTime, Id, Name

Wage = Annotated[float, Field(ge=0, le=1_000_000_000, allow_inf_nan=False)]
MonthlyHours = Annotated[int, Field(ge=0, le=744)]
PayType = Literal["hourly", "salary"]
WeekDays = Annotated[List[Annotated[int, Field(ge=0, le=6)]], Field(max_length=7), AfterValidator(lambda days: sorted(set(days)))]
Band = Literal["morning", "evening"]
ManagementMode = Literal["preferred", "only", "any"]
RoleIds = Annotated[List[Id], Field(max_length=200)]

class BonusOut(BaseModel):
    kind: Literal["per_hour", "percent", "per_shift"]
    amount: float
    week_days: Optional[List[int]]
    on_date: Optional[date]
    start_time: Optional[time]
    end_time: Optional[time]

    model_config = {"from_attributes": True}

class Bonus(BaseModel):
    kind: Literal["per_hour", "percent", "per_shift"]
    amount: Annotated[float, Field(gt=0, le=1_000_000_000, allow_inf_nan=False)]
    week_days: Optional[Annotated[WeekDays, Field(min_length=1)]] = None
    on_date: Optional[date] = None
    start_time: Optional[ClockTime] = None
    end_time: Optional[ClockTime] = None

    @model_validator(mode="after")
    def _when(self):
        if (self.week_days is None) == (self.on_date is None):
            raise PydanticCustomError("bonus_when", "A bonus is for some days of the week or for one date")
        if (self.start_time is None) != (self.end_time is None) or (self.start_time is not None and self.start_time == self.end_time):
            raise PydanticCustomError("bonus_times", "A bonus must end at another time than it starts")
        if self.kind == "percent" and self.amount > 1000:
            raise PydanticCustomError("bonus_percent", "A percentage cannot be greater than 1000")
        return self

class BonusesUpdate(BaseModel):
    bonuses: Annotated[List[Bonus], Field(max_length=20)]
    prefer_days: bool = False  # their days of the week also become days that this person prefers

class EmployeeCreate(BaseModel):
    name: Name
    pay_type: PayType = "hourly"
    hourly_wage: Optional[Wage] = None
    monthly_salary: Optional[Wage] = None
    monthly_hours: MonthlyHours
    branch_id: Id
    is_minor: bool = False
    role_ids: RoleIds = []
    preferred_role_id: Optional[Id] = None
    preferred_days: Optional[WeekDays] = None
    preferred_band: Optional[Band] = None
    management_mode: ManagementMode = "preferred"

class EmployeeUpdate(BaseModel):
    name: Optional[Name] = None
    pay_type: Optional[PayType] = None
    hourly_wage: Optional[Wage] = None
    monthly_salary: Optional[Wage] = None
    monthly_hours: Optional[MonthlyHours] = None
    branch_id: Optional[Id] = None
    is_active: Optional[bool] = None
    is_minor: Optional[bool] = None
    role_ids: Optional[RoleIds] = None  # all of them: those that are not sent are taken away
    preferred_role_id: Optional[Id] = None
    preferred_days: Optional[WeekDays] = None
    preferred_band: Optional[Band] = None
    management_mode: Optional[ManagementMode] = None

class EmployeeOut(BaseModel):
    id: int
    name: str
    pay_type: PayType
    hourly_wage: Optional[float]
    monthly_salary: Optional[float]
    monthly_hours: int
    branch_id: int
    is_active: bool
    is_minor: bool
    preferred_role_id: Optional[int]
    preferred_days: Optional[List[int]]
    preferred_band: Optional[Band]
    management_mode: ManagementMode
    
    model_config = {"from_attributes": True}

class BranchEmployeeOut(EmployeeOut):
    role_ids: List[int]
    bonuses: List[BonusOut]
    access: Literal["none", "invited", "active", "disabled"]
    mail_failed: bool  # the last email to them could not be delivered
    login: Optional[str]
