from pydantic import BaseModel
from typing import Optional

from app.schemas.common import Id, Name

class RoleCreate(BaseModel):
    name: Name
    area_id: Id
    is_management: bool = False
    own_area: Optional[Name] = None  # see RoleUpdate

class RoleUpdate(BaseModel):
    name : Optional[Name] = None
    is_management: Optional[bool] = None
    # If the other roles of its area are not the same, it goes to a new area with this name.
    own_area: Optional[Name] = None
    
class RoleOut(BaseModel):
    id: int 
    name: str
    area_id: int
    is_management: bool
    
    model_config = {"from_attributes": True}
