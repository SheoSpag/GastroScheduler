"""How many people each area needs at each hour. The planner uses the minimum of the area and its peaks: the level of a day only serves to propose them."""
from sqlalchemy.orm import Session

from app.auth.scope import get_visible, lock_branch, not_found
from app.crud.area import check_peaks
from app.crud.audit import record
from app.models import Account, Area, AreaPeak, Branch, DaySettings
from app.schemas.demand import DayLevel, DemandUpdate
from app.utils.demand import propose_day
from app.utils.shift_rules import open_intervals


def propose(db: Session, account: Account, branch_id: int, days: list[DayLevel]):
    """For those days, without saving anything. Management is not proposed: how much of it there is does not depend on the guests."""
    branch = get_visible(db, account, Branch, branch_id)
    settings = {day.week_day: day for day in branch.days_settings}
    proposals = []
    for area in branch.areas:
        if any(role.is_management for role in area.roles):
            continue
        stretches = []
        for day in days:
            for start, end in open_intervals(area, settings, [day.week_day]):
                stretches += [{"start": a, "end": b, "staff": staff} for a, b, staff in propose_day(area.minimum_staff, area.maximum_staff, start, end, day.level)]
        proposals.append({"area_id": area.id, "stretches": stretches})
    return proposals


def set_demand(db: Session, account: Account, branch_id: int, demand: DemandUpdate):
    """All of it or nothing."""
    get_visible(db, account, Branch, branch_id)
    branch = lock_branch(db, branch_id)
    areas = {area.id: area for area in branch.areas}
    for new in demand.areas:
        area = areas.get(new.area_id)
        if area is None:
            raise not_found(Area)
        # What is written is what counts, so the most people at once grows with it.
        area.maximum_staff = max([area.maximum_staff, new.minimum_staff, *(peak.minimum_staff for peak in new.peaks)])
        check_peaks(new.peaks, area.maximum_staff)
        area.minimum_staff = new.minimum_staff
        area.peaks = [AreaPeak(**peak.model_dump()) for peak in new.peaks]

    settings = {day.week_day: day for day in branch.days_settings}
    for day in demand.days:
        if day.week_day not in settings:
            raise not_found(DaySettings)
        settings[day.week_day].level = day.level
    record(db, account, "branch.demand_updated", branch_id, areas=len(demand.areas), days=len(demand.days))
    db.commit()
    return branch.areas
