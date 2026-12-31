"""
The guide that sets up a branch. It collects answers in a draft, by hand or with the assistant, and nothing of it
is used until the owner confirms it: then `apply` checks it with the schemas and the functions of the forms and
saves all of it or nothing. What the branch already has is never changed: the guide only adds what is missing.
"""
from datetime import time

from fastapi import status
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.auth.scope import get_visible, lock_branch, visible
from app.crud.area import check_peaks, new_area
from app.crud.audit import record
from app.crud.company import change_settings
from app.crud.limits import MAX_AREAS
from app.crud.role import new_role
from app.exceptions.customError import CustomError
from app.models import Account, Area, AreaPeak, Branch, Company, DaySettings, Role, SetupGuide
from app.schemas.area import AreaCreate, Peak
from app.schemas.company import CompanySettingsUpdate
from app.schemas.guide import GuideArea, GuideDay, GuideDraft, GuideRules, GuideUpdate
from app.schemas.role import RoleCreate
from app.utils.clock import utcnow
from app.utils.demand import MEALS, NORMAL, propose_day
from app.utils.setup import USUAL_HOURS, fold, management, template_for, templates
from app.utils.shift_rules import MINUTES_PER_DAY, open_intervals

STALE = "Someone else has just changed this. Reload and try again"
RULES = tuple(GuideRules.model_fields)
STAFF_LIMIT = 1000


def minutes_of(moment: time) -> int:
    return moment.hour * 60 + moment.minute

def clock(minutes: int) -> time:
    return time(minutes // 60 % 24, minutes % 60)


# --- What the branch already has ---

def existing(db: Session, branch: Branch) -> dict:
    company = branch.company
    others = db.query(Area.id).join(Branch).filter(Branch.company_id == company.id, Branch.id != branch.id).first()
    usual = all(getattr(company, name) == Company.__table__.c[name].default.arg for name in RULES)
    done = db.query(SetupGuide.branch_id).join(Branch).filter(Branch.company_id == company.id, SetupGuide.status == "done").first()
    roles = db.query(Role.is_management).join(Area).filter(Area.branch_id == branch.id).all()
    return {
        "hours": any(day.is_closed or day.opening != day.closing for day in branch.days_settings),
        "closed": [day.week_day for day in branch.days_settings if day.is_closed],
        "areas": [area.name for area in branch.areas],
        "has_management": any(role.is_management for role in roles),
        # They are of the whole company: once somebody has decided them, or another branch works with them, they stay.
        "rules": not usual or others is not None or done is not None,
    }

def find(db: Session, account: Account, branch_id: int):
    return visible(db, account, SetupGuide).filter(SetupGuide.branch_id == branch_id).one_or_none()

def read_guide(db: Session, account: Account, branch_id: int) -> dict:
    branch = get_visible(db, account, Branch, branch_id)
    return describe(db, branch, find(db, account, branch_id), account.language)

def describe(db: Session, branch: Branch, guide: SetupGuide | None, language: str) -> dict:
    has = existing(db, branch)
    draft = GuideDraft.model_validate(guide.draft if guide else {})
    return {
        "status": guide.status if guide else "new", "step": guide.step if guide else None, "version": guide.version if guide else 0,
        "draft": draft, "problems": problems_of(draft, has), "existing": has,
        "templates": [
            {"name": name, "roles": roles, "minimum_staff": low, "maximum_staff": high, "is_management": manages}
            for manages, usual in ((False, templates(language)), (True, [management(language)])) for name, roles, low, high in usual
        ],
        "messages": guide.messages if guide else [],
    }


# --- The draft ---

def take(db: Session, account: Account, branch_id: int, version: int) -> SetupGuide:
    """The row, for whoever has seen its last version. The first one is made here."""
    get_visible(db, account, Branch, branch_id)
    guide = visible(db, account, SetupGuide).filter(SetupGuide.branch_id == branch_id).populate_existing().with_for_update(of=SetupGuide).one_or_none()
    if version != (guide.version if guide else 0):
        raise CustomError(status.HTTP_409_CONFLICT, STALE)
    if not guide:
        guide = SetupGuide(branch_id=branch_id, status="open", draft={}, messages=[], message_count=0)
        db.add(guide)
    guide.updated_at = utcnow()  # so that there is a new version even if everything else stays the same
    return guide

def save_draft(db: Session, account: Account, branch_id: int, data: GuideUpdate) -> dict:
    guide = take(db, account, branch_id, data.version)
    guide.status, guide.step = data.status, data.step
    guide.draft = data.draft.model_dump(mode="json")
    if data.status == "skipped":
        guide.messages = []
    db.commit()
    return read_guide(db, account, branch_id)

def preview(db: Session, account: Account, branch_id: int, draft: GuideDraft, complete: bool) -> dict:
    """What would be saved, without saving anything."""
    has = existing(db, get_visible(db, account, Branch, branch_id))
    if complete:
        draft = completed(draft, has, account.company, account.language)
    return {"draft": draft, "problems": problems_of(draft, has), "areas": _demand_of(db, branch_id, draft, has)}


# --- What is missing, and usual values for it ---

def problems_of(draft: GuideDraft, has: dict) -> list[dict]:
    found = []
    def add(section, code, key=None):
        found.append({"section": section, "code": code, "key": None if key is None else str(key)})

    days = {day.week_day: day for day in draft.days}
    if not has["hours"]:
        if not any(day.mode for day in days.values()):
            add("days", "days_missing")
        else:
            for number in range(7):
                day = days.get(number)
                if not day or not day.mode:
                    add("days", "day_missing", number)
                elif day.mode == "open" and (day.opening is None or day.closing is None or day.opening == day.closing):
                    add("days", "hours_missing", number)
            if len(days) == 7 and all(day.mode == "closed" for day in days.values()):
                add("days", "always_closed")

    if not has["areas"] and not any(not area.is_management for area in draft.areas):
        add("areas", "areas_missing")
    if len(has["areas"]) + len(draft.areas) > MAX_AREAS:
        add("areas", "too_many")
    taken = {fold(name) for name in has["areas"]}
    for area in draft.areas:
        section = "management" if area.is_management else "areas"
        if not area.name:
            add(section, "name_missing", area.key)
        elif fold(area.name) in taken:
            add(section, "name_taken", area.key)
        taken.add(fold(area.name))
        if area.minimum_staff is None or area.maximum_staff is None:
            add(section, "staff_missing", area.key)
        elif area.maximum_staff < max(1, area.minimum_staff):
            add(section, "staff_order", area.key)
        roles = [fold(role) for role in area.roles if role]
        if not roles or len(roles) < len(area.roles):
            add(section, "roles_missing", area.key)
        elif len(set(roles)) < len(roles):
            add(section, "role_repeated", area.key)
        if (area.opening_time is None) != (area.closing_time is None):
            add(section, "area_hours", area.key)
        if area.peaks is not None and not _valid_peaks(area.peaks):
            add(section, "peaks_wrong", area.key)

    if not has["has_management"]:
        if draft.has_management is None:
            add("management", "management_missing")
        elif draft.has_management != any(area.is_management for area in draft.areas):
            add("management", "management_area")
    if draft.areas and any(_works(day) and day.level is None for day in _week(draft, has)):
        add("demand", "level_missing")
    if not has["rules"]:
        if draft.rules is None or None in draft.rules.model_dump().values():
            add("rules", "rules_missing")
        elif not _valid_rules(draft.rules):
            add("rules", "rules_wrong")
    return found

def _valid_rules(rules: GuideRules) -> bool:
    try:
        CompanySettingsUpdate(**rules.model_dump())
    except ValidationError:
        return False
    return rules.min_shift_minutes <= rules.max_shift_minutes

def _valid_peaks(peaks: list[Peak]) -> bool:
    try:
        check_peaks(peaks, STAFF_LIMIT)
    except CustomError:
        return False
    return True

def _works(day: GuideDay) -> bool:
    return day.mode in ("open", "free")

def _week(draft: GuideDraft, has: dict) -> list[GuideDay]:
    """The seven days. If the branch already has hours, those of the draft do not count, only how busy each day is."""
    days = {day.week_day: day for day in draft.days}
    week = [days.get(number) or GuideDay(week_day=number) for number in range(7)]
    if not has["hours"]:
        return week
    return [day.model_copy(update={"mode": "closed" if day.week_day in has["closed"] else "free"}) for day in week]

def completed(draft: GuideDraft, has: dict, company: Company, language: str) -> GuideDraft:
    """The same draft without anything missing. What is filled in here is marked, so that nobody takes it for an answer."""
    new = draft.model_copy(deep=True)
    marks = set(new.suggested)

    if not has["hours"]:
        days = {day.week_day: day for day in new.days}
        known = [day for day in days.values() if day.mode == "open" and day.opening is not None and day.closing is not None and day.opening != day.closing]
        said = any(day.mode in ("open", "free") for day in days.values())
        for number in range(7):
            day = days.setdefault(number, GuideDay(week_day=number))
            if not day.mode:
                # If they named the days that it opens, it does not on the others. If only those that it does not, it opens on the others.
                day.mode = "closed" if said else "open"
                marks.add(f"day:{number}")
            if day.mode == "open" and day not in known:
                like = min(known, key=lambda other: abs(other.week_day - number), default=None)
                day.opening, day.closing = (like.opening, like.closing) if like else map(clock, USUAL_HOURS)
                marks.add(f"day:{number}")
        if all(day.mode == "closed" for day in days.values()):
            for day in days.values():
                day.mode, day.opening, day.closing = "open", *map(clock, USUAL_HOURS)
            marks.update(f"day:{number}" for number in range(7))
        new.days = [days[number] for number in range(7)]

    if not has["areas"] and not any(not area.is_management for area in new.areas):
        for place, (name, *_) in enumerate(templates(language)[:2]):
            area = GuideArea(key=free_key(new), name=name)
            new.areas.insert(place, area)
            marks.add(f"area:{area.key}")
    if not has["has_management"]:
        if new.has_management is None:
            new.has_management = any(area.is_management for area in new.areas)
            marks.add("management")
        if new.has_management and not any(area.is_management for area in new.areas):
            new.areas.append(GuideArea(key=free_key(new), name=management(language)[0], is_management=True))
        if not new.has_management:
            new.areas = [area for area in new.areas if not area.is_management]
    for area in new.areas:
        roles, low, high = management(language)[1:] if area.is_management else template_for(area.name, language)
        if area.minimum_staff is None or area.maximum_staff is None or area.maximum_staff < max(1, area.minimum_staff):
            if area.minimum_staff is None and area.maximum_staff is None:
                area.minimum_staff, area.maximum_staff = low, high
            elif area.minimum_staff is None:
                area.minimum_staff = min(low, area.maximum_staff)
            else:
                area.maximum_staff = max(1, area.minimum_staff, area.maximum_staff or 0)
            area.maximum_staff = max(1, area.maximum_staff)
            marks.add(f"staff:{area.key}")
        if not any(area.roles):
            area.roles = list(roles)
            marks.add(f"roles:{area.key}")
        area.roles = [role for index, role in enumerate(area.roles) if role and fold(role) not in {fold(other) for other in area.roles[:index]}]
        if (area.opening_time is None) != (area.closing_time is None):
            area.opening_time = area.closing_time = None

    if new.areas:
        new.days = _week(new, has)
        for day in new.days:
            if _works(day) and day.level is None:
                day.level = NORMAL
                marks.add(f"level:{day.week_day}")
    if not has["rules"]:
        current = GuideRules(**{name: getattr(company, name) for name in RULES})
        if new.rules is None or not _valid_rules(filled := new.rules.model_copy(update={name: getattr(current, name) for name in RULES if getattr(new.rules, name) is None})):
            filled = current
        if filled != new.rules:
            new.rules = filled
            marks.add("rules")
    new.suggested = sorted(marks)
    return new

def free_key(draft: GuideDraft) -> str:
    used = {area.key for area in draft.areas}
    return next(key for number in range(1, 1000) if (key := f"a{number}") not in used)


# --- From the draft to what is saved ---

def _settings_of(day: GuideDay) -> dict:
    is_open = day.mode == "open" and day.opening is not None and day.closing is not None
    return {"is_closed": day.mode == "closed", "opening": day.opening if is_open else time(), "closing": day.closing if is_open else time()}

def _window(rush, opens: int) -> tuple[int, int]:
    """In minutes from midnight of the day it opens: for a bar that opens at 20:00, 00:30 is already the next day."""
    start, end = minutes_of(rush.start), minutes_of(rush.end)
    end += MINUTES_PER_DAY if end <= start else 0
    later = MINUTES_PER_DAY if end <= opens else 0
    return start + later, end + later

def _peaks_of(area: GuideArea, days: list[GuideDay], settings: dict) -> tuple[list[Peak], list[list]]:
    """Its peaks, and the proposal of each day on its own."""
    if area.minimum_staff is None or area.maximum_staff is None or (area.opening_time is None) != (area.closing_time is None):
        return [], [[] for _ in days]
    shape = Area(opening_time=area.opening_time or time(), closing_time=area.closing_time or time())
    proposal = []
    for day in days:
        stretches = []
        # How much management there is does not depend on the guests.
        if not area.is_management and day.mode != "closed":
            for start, end in open_intervals(shape, settings, [day.week_day]):
                meals = [_window(rush, start % MINUTES_PER_DAY) for rush in day.rush] or MEALS
                stretches += [{"start": a, "end": b, "staff": staff} for a, b, staff in propose_day(area.minimum_staff, area.maximum_staff, start, end, day.level or NORMAL, meals)]
        proposal.append(stretches)
    if area.peaks is not None:
        return area.peaks, proposal
    return [
        Peak(week_day=item["start"] // MINUTES_PER_DAY % 7, start_time=clock(item["start"]), end_time=clock(item["end"]), minimum_staff=item["staff"])
        for stretches in proposal for item in stretches
    ], proposal

def _demand_of(db: Session, branch_id: int, draft: GuideDraft, has: dict) -> list[dict]:
    if has["hours"]:
        settings = {day.week_day: day for day in db.query(DaySettings).filter(DaySettings.branch_id == branch_id)}
    else:
        settings = {day.week_day: DaySettings(week_day=day.week_day, **_settings_of(day)) for day in draft.days}
    result = []
    for area in draft.areas:
        peaks, days = _peaks_of(area, _week(draft, has), settings)
        result.append({"key": area.key, "peaks": peaks, "days": days})
    return result

def apply(db: Session, owner: Account, branch_id: int, version: int, draft: GuideDraft) -> dict:
    """All of it or nothing."""
    get_visible(db, owner, Branch, branch_id)
    # Alone with the branch: somebody could be writing its hours by hand.
    branch = lock_branch(db, branch_id, to_generate=True)
    guide = take(db, owner, branch_id, version)
    has = existing(db, branch)
    if problems_of(draft, has):
        raise CustomError(status.HTTP_422_UNPROCESSABLE_CONTENT, "There are answers missing")

    demand = {area["key"]: area["peaks"] for area in _demand_of(db, branch_id, draft, has)}
    settings = {day.week_day: day for day in branch.days_settings}
    for day in _week(draft, has):
        if not has["hours"]:
            for name, value in _settings_of(day).items():
                setattr(settings[day.week_day], name, value)
        if draft.areas and day.level and _works(day) and settings[day.week_day].level is None:
            settings[day.week_day].level = day.level
    if not has["hours"]:
        record(db, owner, "branch.hours_set", branch_id)

    for item in draft.areas:
        peaks = demand[item.key]
        highest = max([item.maximum_staff, *(peak.minimum_staff for peak in peaks)])
        area = new_area(db, owner, AreaCreate(
            name=item.name, emoji=item.emoji, branch_id=branch_id, opening_time=item.opening_time or time(), closing_time=item.closing_time or time(),
            minimum_staff=item.minimum_staff, maximum_staff=highest,
        ))
        check_peaks(peaks, highest)
        area.peaks = [AreaPeak(**peak.model_dump()) for peak in peaks]
        db.flush()
        for name in item.roles:
            new_role(db, owner, RoleCreate(name=name, area_id=area.id, is_management=item.is_management))
    if not has["rules"]:
        change_settings(db, owner, branch.company_id, CompanySettingsUpdate(**draft.rules.model_dump()))

    # That there is no management is an answer, not something missing, for whoever opens it again.
    left = {"has_management": False} if not has["has_management"] and not draft.has_management else {}
    guide.status, guide.step, guide.draft, guide.messages = "done", None, left, []
    owner.tour_pending = True
    record(db, owner, "guide.applied", branch_id, areas=len(draft.areas), roles=sum(len(area.roles) for area in draft.areas))
    db.commit()
    db.expire_all()  # the areas of the branch were read before creating them
    return read_guide(db, owner, branch_id)
