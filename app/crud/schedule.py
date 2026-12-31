from collections import defaultdict
from datetime import date, datetime, time, timedelta
from contextlib import contextmanager
from threading import Lock as ThreadLock

from fastapi import status
from sqlalchemy.orm import Session

from app.auth.scope import get_visible, lock_branch
from app.crud.audit import record
from app.exceptions.customError import CustomError
from app.models import Account, Area, Branch, Employee, Lock, Role, Shift
from app.utils.clock import today
from app.utils.shift_rules import MINUTES_PER_DAY, SchedulingRules, break_minutes, open_intervals, weekly_minutes
from services.scheduler import AreaDemand, Worker, solve_week

# Each generation takes all the processor, a thread and a connection for up to a minute.
MAX_SIMULTANEOUS = 2
_generating = []  # the companies
_generating_lock = ThreadLock()


@contextmanager
def _turn(company_id: int):
    """Only one per company, so that none can take the place of the others."""
    with _generating_lock:
        if company_id in _generating or len(_generating) >= MAX_SIMULTANEOUS:
            raise CustomError(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="The server is busy generating other schedules. Try again in a minute", headers={"Retry-After": "60"})
        _generating.append(company_id)
    try:
        yield
    finally:
        with _generating_lock:
            _generating.remove(company_id)


def next_monday(today: date) -> date:
    return today + timedelta(days=7 - today.weekday())


def generate_weekly_schedule(db: Session, account: Account, branch_id: int, week_start: date | None = None, replace_existing: bool = False):
    """Pinned shifts stay where they are, and the rest of the week is planned around them."""
    week_start = week_start or next_monday(today(account.company))
    check_monday(week_start)
    rules = account.company.rules

    get_visible(db, account, Branch, branch_id)
    branch = lock_branch(db, branch_id, to_generate=True)

    if not branch.areas:
        raise CustomError(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="The branch has no areas to schedule")
    for area in branch.areas:
        if area.minimum_staff > area.maximum_staff:
            raise CustomError(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"Area '{area.name}' has a minimum staff greater than its maximum")

    old_shift_ids = _branch_shift_ids(db, branch_id, week_start)
    if old_shift_ids and not replace_existing:
        raise CustomError(status_code=status.HTTP_409_CONFLICT, detail="The branch already has shifts for that week. Send replace_existing=true to replace them")

    employees = db.query(Employee).filter(Employee.branch_id == branch_id, Employee.is_active, Employee.is_minor.is_(False)).order_by(Employee.id).all()
    areas = build_areas(db, branch, week_start, old_shift_ids, rules)
    workers = _build_workers(db, employees, week_start, old_shift_ids, rules)

    with _turn(account.company_id):
        solution = solve_week(areas, workers, rules)

    if solution.status == "timeout":
        raise CustomError(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="No schedule was found within the time limit, but it was not proven impossible either. Try again with more staff or fewer restrictions")
    if solution.status == "infeasible":
        raise CustomError(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=_explain(solution.gaps, branch, week_start))

    if old_shift_ids:
        db.query(Shift).filter(Shift.id.in_(old_shift_ids)).delete(synchronize_session=False)

    shifts = _build_shifts(solution.assignments, employees, week_start)
    db.add_all(shifts)
    record(db, account, "schedule.generated", branch_id, week_start=week_start.isoformat(), shifts=len(shifts), replaced=len(old_shift_ids))
    db.commit()

    # With the pinned ones, which are also hours of their contract.
    assigned = defaultdict(float)
    for shift in db.query(Shift).filter(Shift.employee_id.in_([employee.id for employee in employees]), Shift.date >= week_start, Shift.date < week_start + timedelta(days=7)):
        minutes = (shift.end_date_time - shift.start_date_time).total_seconds() / 60
        assigned[shift.employee_id] += (minutes if rules.breaks_paid else minutes - break_minutes(minutes)) / 60

    return {
        "week_start": week_start,
        "status": solution.status,
        "shifts": shifts,
        "employees": [
            {
                "employee_id": employee.id,
                "name": employee.name,
                "contracted_hours": round(weekly_minutes(employee.monthly_hours) / 60, 2),
                "assigned_hours": assigned[employee.id],
            }
            for employee in employees
        ],
    }


def check_monday(week_start: date):
    if week_start.weekday() != 0:
        raise CustomError(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="week_start must be a Monday")


def _branch_shift_ids(db: Session, branch_id: int, week_start: date):
    """Those the planner may replace."""
    rows = (
        db.query(Shift.id)
        .join(Role, Shift.role_id == Role.id)
        .join(Area, Role.area_id == Area.id)
        .filter(Area.branch_id == branch_id, Shift.date >= week_start, Shift.date < week_start + timedelta(days=7), Shift.is_pinned.is_(False))
    )
    return [row.id for row in rows]


def _build_peaks(area: Area):
    """They may end on the next day. The week goes round: those of Sunday also count at its start, and those of early Monday when Sunday closes after midnight."""
    peaks = []
    for peak in area.peaks:
        start, end = (peak.week_day * MINUTES_PER_DAY + moment.hour * 60 + moment.minute for moment in (peak.start_time, peak.end_time))
        end += MINUTES_PER_DAY if end <= start else 0
        peaks.append((start, end, peak.minimum_staff))
        if end > 7 * MINUTES_PER_DAY:
            peaks.append((start - 7 * MINUTES_PER_DAY, end - 7 * MINUTES_PER_DAY, peak.minimum_staff))
        elif peak.week_day == 0:
            peaks.append((start + 7 * MINUTES_PER_DAY, end + 7 * MINUTES_PER_DAY, peak.minimum_staff))
    return peaks


def build_areas(db: Session, branch: Branch, week_start: date, ignored_shift_ids, rules: SchedulingRules, to_plan: bool = True):
    """What each area needs in the week. Without `to_plan`, only to look at it, one that never opens is not an error."""
    settings = {day.week_day: day for day in branch.days_settings}
    by_id, names = {}, {area.id: area.name for area in branch.areas}
    management = {area_id for area_id, in db.query(Role.area_id).join(Role.area).filter(Area.branch_id == branch.id, Role.is_management)}
    for area in branch.areas:
        intervals = open_intervals(area, settings, range(7))
        if intervals:
            by_id[area.id] = AreaDemand(
                id=area.id, min_staff=area.minimum_staff, max_staff=area.maximum_staff, intervals=intervals, peaks=_build_peaks(area), gives_way=area.id in management,
            )
        elif area.minimum_staff and to_plan and area.id not in management:
            always_closed = len(settings) == 7 and all(day.is_closed for day in settings.values())
            reason = "the branch is closed every day" if always_closed else "its hours and the branch's hours do not overlap"
            raise CustomError(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"Area '{area.name}' never opens: {reason}")

    # A shift from the Sunday before may still be going on when this week starts, and the other way round.
    # The pinned ones of this week are also taken into account here.
    ignored = set(ignored_shift_ids)
    nearby = (
        db.query(Shift, Role.area_id)
        .join(Role, Shift.role_id == Role.id)
        .filter(Role.area_id.in_(by_id), Shift.date >= week_start - timedelta(days=1), Shift.date <= week_start + timedelta(days=7))
    )
    for shift, area_id in nearby:
        if shift.id not in ignored:
            midnight = datetime.combine(week_start, time())
            by_id[area_id].other_shifts.append(tuple((moment - midnight).total_seconds() / 60 for moment in (shift.start_date_time, shift.end_date_time)))

    too_late = 7 * MINUTES_PER_DAY + rules.max_shift_minutes
    for demand in by_id.values() if to_plan else ():
        already_covered = any(end >= too_late for _, end in demand.other_shifts)
        if demand.min_staff and not demand.gives_way and demand.intervals[-1][1] >= too_late and not already_covered:
            raise CustomError(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"Area '{names[demand.id]}' opens on Sunday until too late on Monday: shifts must start before Sunday's midnight and cannot last until it closes")
    return list(by_id.values())


def _build_workers(db: Session, employees, week_start: date, ignored_shift_ids, rules: SchedulingRules):
    ids = [employee.id for employee in employees]
    ignored = set(ignored_shift_ids)
    blocked, fixed = defaultdict(set), defaultdict(list)

    locks = db.query(Lock).filter(Lock.employee_id.in_(ids), Lock.locked_date >= week_start, Lock.locked_date < week_start + timedelta(days=7))
    for lock in locks:
        blocked[lock.employee_id].add((lock.locked_date - week_start).days)

    # The Sunday before and the Monday after also matter, because of the rest between shifts.
    nearby = db.query(Shift).filter(Shift.employee_id.in_(ids), Shift.date >= week_start - timedelta(days=1), Shift.date <= week_start + timedelta(days=7))
    for shift in nearby:
        if shift.id in ignored:
            continue
        fixed[shift.employee_id].append(_interval(shift, week_start))
        blocked[shift.employee_id].add((shift.date - week_start).days)

    def preferences(employee):
        management = {role.area_id for role in employee.roles if role.is_management}
        chosen = {role.area_id for role in employee.roles if role.id == employee.preferred_role_id}
        return {
            "avoided_areas": {role.area_id for role in employee.roles} - management if employee.leads else set(),
            "preferred_areas": chosen and (chosen | management if employee.leads else chosen),
            "preferred_days": set(employee.preferred_days or []),
            "preferred_band": employee.preferred_band,
        }

    return [
        Worker(
            id=employee.id,
            contracted_minutes=max(0, weekly_minutes(employee.monthly_hours)),
            area_ids={role.area_id for role in employee.roles if role.is_management or not (employee.leads and employee.management_mode == "only")},
            blocked_days=blocked[employee.id],
            fixed_shifts=fixed[employee.id],
            breaks_paid=rules.breaks_paid,
            **preferences(employee),
        )
        for employee in employees
    ]


def _interval(shift: Shift, week_start: date):
    """Minutes from Monday 00:00, rounded outwards so that seconds never shorten a rest."""
    midnight = datetime.combine(week_start, time())
    minute = timedelta(minutes=1)
    return (shift.start_date_time - midnight) // minute, -((midnight - shift.end_date_time) // minute)


def _build_shifts(assignments, employees, week_start: date):
    midnight = datetime.combine(week_start, time())
    by_id = {employee.id: employee for employee in employees}
    role_load = defaultdict(int)
    shifts = []

    for item in sorted(assignments, key=lambda a: (a.start, a.area_id, a.worker_id)):
        # Staffing is defined per area, so among the employee's roles there, use the one they prefer or the least covered that day.
        employee = by_id[item.worker_id]
        roles = [role for role in employee.roles if role.area_id == item.area_id]
        role = min(roles, key=lambda r: (r.id != employee.preferred_role_id, role_load[item.day, r.id], r.id))
        role_load[item.day, role.id] += item.end - item.start
        shifts.append(Shift(
            start_date_time=midnight + timedelta(minutes=item.start),
            end_date_time=midnight + timedelta(minutes=item.end),
            date=week_start + timedelta(days=item.day),
            employee_id=item.worker_id,
            role_id=role.id,
        ))
    return shifts


def _explain(gaps, branch: Branch, week_start: date):
    midnight = datetime.combine(week_start, time())
    names = {area.id: area.name for area in branch.areas}
    return {
        "message": "The minimum staff cannot be covered with the current employees and rules. The gaps show the best coverage found.",
        "missing_staff_hours": sum(gap.missing_staff * (gap.end - gap.start) for gap in gaps) / 60,
        "gaps": [
            {
                "area_id": gap.area_id,
                "area": names[gap.area_id],
                "start": (midnight + timedelta(minutes=gap.start)).isoformat(),
                "end": (midnight + timedelta(minutes=gap.end)).isoformat(),
                "missing_staff": gap.missing_staff,
                "employees_who_could_cover": gap.available_workers,
            }
            for gap in gaps
        ],
    }
