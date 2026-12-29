from pydantic import BaseModel
from typing import Optional

from app.schemas.common import Address, Id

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

    model_config = {"from_attributes": True} 
