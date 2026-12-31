from pydantic import BaseModel
from typing import List, Optional

from app.schemas.area import AreaOut
from app.schemas.common import Address, Id
from app.schemas.day_settings import SettingsOut
from app.schemas.employee import BranchEmployeeOut
from app.schemas.lock import LockOut
from app.schemas.role import RoleOut

class BranchCreate(BaseModel):
    address: Address
    company_id: Id

class BranchUpdate(BaseModel):
    address: Optional[Address] = None
    company_id: Optional[Id] = None
    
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

