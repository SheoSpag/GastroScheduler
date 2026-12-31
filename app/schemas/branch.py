from datetime import date
from typing import List, Optional

from pydantic import BaseModel

from app.schemas.area import AreaOut
from app.schemas.common import Address, Id
from app.schemas.cover import CoverOut
from app.schemas.day_settings import SettingsOut
from app.schemas.employee import BranchEmployeeOut
from app.schemas.lock import LockOut
from app.schemas.request import BranchRequestOut
from app.schemas.role import RoleOut

class BranchCreate(BaseModel):
    address: Address
    company_id: Id

class BranchUpdate(BaseModel):
    address: Optional[Address] = None
    company_id: Optional[Id] = None
    
class BranchNews(BaseModel):
    """What waits for a manager, for the bell. The rest of it is worked out from the shifts."""
    requests: List[BranchRequestOut]
    published: List[date]  # the Mondays of the weeks that are, of those that were asked for
    covers: List[CoverOut]
    hours_waiting: int  # to be approved

class BranchOut(BaseModel):
    id: int
    address: str
    company_id: int
    clock_enabled: bool

    model_config = {"from_attributes": True}

class BranchBase(BaseModel):
    areas: List[AreaOut]
    roles: List[RoleOut]
    employees: List[BranchEmployeeOut]
    settings: List[SettingsOut]
    locks: List[LockOut]

