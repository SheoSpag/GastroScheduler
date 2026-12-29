from pydantic import BaseModel
from typing import Optional

from app.schemas.common import Id, Name

class RoleCreate(BaseModel):
    name: Name
    area_id: Id

class RoleUpdate(BaseModel):
    name : Optional[Name] = None
    
class RoleOut(BaseModel):
    id: int 
    name: str
    area_id: int
    
    model_config = {"from_attributes": True}
