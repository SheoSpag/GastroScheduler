from pydantic import BaseModel

from app.schemas.common import Name

class CompanyUpdate(BaseModel):
    name: Name

class CompanyOut(BaseModel):
    id: int
    name: str
    
    model_config = {"from_attributes": True}
