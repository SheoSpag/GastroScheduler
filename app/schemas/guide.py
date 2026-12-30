"""
What the guide knows about a branch while it is being filled in. Here almost everything can be missing: what it
needs to be saved is checked by app/crud/guide.py with the same schemas as the forms.
"""
from typing import Annotated, List, Literal, Optional

from pydantic import AfterValidator, BaseModel, Field, StringConstraints

from app.crud.limits import MAX_AREAS, MAX_ROLES, MESSAGE_LENGTH
from app.schemas.area import Peaks
from app.schemas.common import ClockTime, Emoji, _printable, _single_line

Step = Literal["days", "areas", "management", "demand", "rules", "review"]
Draft = Annotated[str, StringConstraints(strip_whitespace=True, max_length=120), AfterValidator(_single_line)]  # it can be empty
Key = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]{1,12}$")]
Mark = Annotated[str, StringConstraints(max_length=40), AfterValidator(_single_line)]
Staff = Annotated[int, Field(ge=0, le=1000)]


class Window(BaseModel):
    start: ClockTime
    end: ClockTime

class GuideDay(BaseModel):
    week_day: int = Field(ge=0, le=6)
    mode: Optional[Literal["open", "free", "closed"]] = None  # free: each area has its own hours
    opening: Optional[ClockTime] = None
    closing: Optional[ClockTime] = None
    level: Optional[Literal[1, 2, 3]] = None  # quiet, normal, busy
    rush: Annotated[List[Window], Field(max_length=3)] = []  # when there is most work; without any, the usual hours of meals

class GuideArea(BaseModel):
    key: Key
    name: Draft = ""
    emoji: Optional[Emoji] = None
    opening_time: Optional[ClockTime] = None  # without both, it follows the branch
    closing_time: Optional[ClockTime] = None
    minimum_staff: Optional[Staff] = None
    maximum_staff: Optional[Staff] = None
    is_management: bool = False
    roles: Annotated[List[Draft], Field(max_length=MAX_ROLES)] = []
    peaks: Optional[Peaks] = None  # only if somebody has written the numbers: otherwise they come from the days

class GuideRules(BaseModel):
    min_shift_minutes: Optional[int] = None
    max_shift_minutes: Optional[int] = None
    min_rest_minutes: Optional[int] = None
    max_days_per_week: Optional[int] = None
    max_week_minutes: Optional[int] = None
    notice_days: Optional[int] = None
    breaks_paid: Optional[bool] = None

class GuideDraft(BaseModel):
    days: Annotated[List[GuideDay], Field(max_length=7)] = []
    areas: Annotated[List[GuideArea], Field(max_length=MAX_AREAS)] = []
    has_management: Optional[bool] = None  # None: nobody has asked
    rules: Optional[GuideRules] = None
    suggested: Annotated[List[Mark], Field(max_length=300)] = []  # what the app proposed: "day:4", "level:4", "staff:<key>", "rules"…
    unclear: Annotated[List[Annotated[str, StringConstraints(strip_whitespace=True, max_length=200), AfterValidator(_single_line)]], Field(max_length=10)] = []

class GuideUpdate(BaseModel):
    version: int
    status: Literal["open", "skipped"] = "open"
    step: Optional[Step] = None
    draft: GuideDraft

class GuideApply(BaseModel):
    version: int
    draft: GuideDraft

class GuidePreviewRequest(BaseModel):
    draft: GuideDraft
    complete: bool = False  # fill in what is missing with usual values

class GuideMessage(BaseModel):
    version: int
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MESSAGE_LENGTH), AfterValidator(_printable)]

class Problem(BaseModel):
    section: Literal["days", "areas", "management", "demand", "rules"]
    code: str
    key: Optional[str] = None  # of the area, or the number of the day

class Stretch(BaseModel):
    start: int  # minutes from Monday 00:00
    end: int
    staff: int

class AreaPreview(BaseModel):
    key: str
    peaks: Peaks
    days: List[List[Stretch]]  # what is proposed for each day, whatever is written in `peaks`

class GuidePreview(BaseModel):
    draft: GuideDraft
    problems: List[Problem]
    areas: List[AreaPreview]

class Existing(BaseModel):
    """What the branch already has: the guide shows it and never changes it."""
    hours: bool
    closed: List[int]
    areas: List[str]
    has_management: bool
    rules: bool

class Template(BaseModel):
    name: str
    roles: List[str]
    minimum_staff: int
    maximum_staff: int
    is_management: bool = False

class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    text: str

class Assistant(BaseModel):
    available: bool
    reason: Optional[Literal["off", "messages", "budget"]] = None
    messages_left: int = 0
    max_length: int = 0

class GuideOut(BaseModel):
    status: Literal["new", "open", "skipped", "done"]
    step: Optional[str]
    version: int
    draft: GuideDraft
    problems: List[Problem]
    existing: Existing
    templates: List[Template]
    messages: List[ChatMessage]
    assistant: Assistant
