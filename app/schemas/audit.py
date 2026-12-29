from datetime import datetime
from typing import Optional

from pydantic import BaseModel

from app.schemas.publication import PublishedBy

class AuditOut(BaseModel):
    id: int
    action: str
    entity_id: Optional[int]
    data: dict
    actor: str
    account: Optional[PublishedBy]
    created_at: datetime  # UTC

    model_config = {"from_attributes": True}
