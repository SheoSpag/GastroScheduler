from typing import Annotated, List, Literal

from pydantic import BaseModel, Field, model_validator
from pydantic_core import PydanticCustomError

from app.schemas.area import Peaks
from app.schemas.common import Id


class DayLevel(BaseModel):
    week_day: int = Field(ge=0, le=6)
    level: Literal[1, 2, 3]  # quiet, normal, busy

Days = Annotated[List[DayLevel], Field(max_length=7)]

def _only_once(values):
    if len(values) != len(set(values)):
        raise PydanticCustomError("repeated", "Each day and each area can be sent only once")

class ProposalRequest(BaseModel):
    days: Annotated[Days, Field(min_length=1)]

    @model_validator(mode="after")
    def check(self):
        _only_once([day.week_day for day in self.days])
        return self

class AreaDemandIn(BaseModel):
    area_id: Id
    minimum_staff: int = Field(ge=0, le=1000)
    peaks: Peaks

class DemandUpdate(BaseModel):
    """What is sent replaces what there was. The days and the areas that are not sent stay as they are."""
    days: Days = []
    areas: Annotated[List[AreaDemandIn], Field(max_length=500)] = []

    @model_validator(mode="after")
    def check(self):
        _only_once([day.week_day for day in self.days])
        _only_once([area.area_id for area in self.areas])
        return self

class Stretch(BaseModel):
    start: int  # minutes from Monday 00:00
    end: int
    staff: int

class AreaProposal(BaseModel):
    area_id: int
    stretches: List[Stretch]
