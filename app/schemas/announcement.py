from datetime import date, datetime
from typing import Annotated, Optional

from pydantic import AfterValidator, BaseModel, StringConstraints

from app.schemas.common import Name, _printable

Body = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000), AfterValidator(_printable)]

class AnnouncementCreate(BaseModel):
    title: Name
    body: Body
    expires_on: Optional[date] = None

class AnnouncementOut(BaseModel):
    id: int
    title: str
    body: str
    expires_on: Optional[date]
    created_at: datetime  # UTC

    model_config = {"from_attributes": True}
