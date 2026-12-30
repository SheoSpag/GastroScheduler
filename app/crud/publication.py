"""
From the working copy to what employees see. Managers edit `shift`; publishing a week copies it into a new
version that is never changed, and tells the people whose shifts are different from the version before.
"""
import hashlib
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from itertools import zip_longest

from fastapi import status
from sqlalchemy.orm import Session, joinedload, selectinload

from app.auth.scope import get_visible, lock_branch, visible
from app.crud.audit import record
from app.crud.notification import notify
from app.crud.schedule import build_areas, check_monday
from app.crud.shift import find_problems, openings_of
from app.exceptions.customError import CustomError
from app.models import Account, Area, Branch, Employee, Lock, PublishedShift, Role, ScheduleVersion, Shift
from app.utils.clock import elapsed_minutes, now as local_now, today
from app.utils.shift_rules import MINOR_REST_MINUTES, MINUTES_PER_DAY, break_minutes, weekly_minutes
from services.scheduler import Assignment, uncovered

WEEK = timedelta(days=7)
ERROR, WARNING = "error", "warning"


def _minutes(shift) -> int:
    return round((shift.end_date_time - shift.start_date_time).total_seconds() / 60)

def _break(shift) -> int:
    return break_minutes(_minutes(shift), shift.employee.is_minor) if isinstance(shift, Shift) else shift.break_minutes

def _draft(db: Session, branch_id: int, week_start: date):
    query = db.query(Shift).join(Shift.role).join(Role.area).filter(Area.branch_id == branch_id, Shift.date >= week_start, Shift.date < week_start + WEEK)
    options = joinedload(Shift.role).joinedload(Role.area), joinedload(Shift.employee).selectinload(Employee.roles)
    return query.options(*options).order_by(Shift.start_date_time, Shift.id).all()

def _versions(db: Session, branch_id: int, week_start: date):
    return db.query(ScheduleVersion).options(joinedload(ScheduleVersion.published_by)).filter(
        ScheduleVersion.branch_id == branch_id, ScheduleVersion.week_start == week_start,
    )

def _with_shifts(query):
    return query.options(selectinload(ScheduleVersion.shifts).joinedload(PublishedShift.employee))

def _revision(shifts, issues) -> str:
    """
    Changes whenever the week does, whatever changed it: another manager, the planner or a deleted job. Also if
    there is an error that was not there, such as a day blocked meanwhile: nobody accepts what they have not seen.
    """
    lines = sorted(f"{s.employee_id}|{s.role_id}|{s.start_date_time.isoformat()}|{s.end_date_time.isoformat()}|{_break(s)}" for s in shifts)
    lines += sorted(f"{issue['shift_id']}|{issue['detail']}" for issue in issues if issue["level"] == ERROR)
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()[:32]


def _summary(shift):
    is_draft = isinstance(shift, Shift)
    return {
        "start_date_time": shift.start_date_time, "end_date_time": shift.end_date_time,
        "area": shift.role.area.name if is_draft else shift.area_name, "role": shift.role.name if is_draft else shift.role_name,
        "break_minutes": _break(shift),
    }

def compare(before, after, moment: datetime | None = None):
    """
    What is different between two versions of a week, by person and day. Who was erased is not mentioned. The
    break of what ended before `moment` is the one that it had, although that person would have another one today.
    """
    days = defaultdict(lambda: ([], []))
    names = {}
    for side, shifts in enumerate((before, after)):
        for shift in shifts:
            if shift.employee_id is not None:
                days[shift.date, shift.employee_id][side].append(shift)
                names[shift.employee_id] = shift.employee.name

    changes = []
    for (day, employee_id), sides in sorted(days.items()):
        def content(shift):
            ended = moment and shift.end_date_time <= moment
            return shift.start_date_time, shift.end_date_time, shift.role_id, 0 if ended else _break(shift)
        old, new = (sorted(side, key=content) for side in sides)
        for was, now in zip_longest(old, new):
            if was and now and content(was) == content(now):
                continue
            changes.append({
                "employee_id": employee_id, "name": names[employee_id], "date": day,
                "kind": "changed" if was and now else "removed" if was else "added",
                "before": _summary(was) if was else None, "after": _summary(now) if now else None,
            })
    return changes


def _issues(db: Session, account: Account, branch: Branch, week_start: date, shifts, changes):
    """
    What should be looked at before publishing. An error is a shift that could not be created today, for example
    because the day was blocked later. A warning is something that may be intended.
    """
    rules = account.company.rules
    issues = []

    def add(level, detail, **where):
        issues.append({"level": level, "detail": detail, "employee_id": None, "name": None, "shift_id": None, "area": None, "start": None, "end": None, "count": None, **where})

    ids = {shift.employee_id for shift in shifts}
    near = db.query(Shift).filter(Shift.employee_id.in_(ids), Shift.date >= week_start - timedelta(days=1), Shift.date <= week_start + WEEK).all()
    by_employee = defaultdict(list)
    for shift in near:
        by_employee[shift.employee_id].append(shift)
    blocked = {(lock.employee_id, lock.locked_date) for lock in db.query(Lock).filter(Lock.employee_id.in_(ids), Lock.locked_date >= week_start, Lock.locked_date < week_start + WEEK)}
    settings = {day.week_day: day for day in branch.days_settings}
    openings = {}

    moment = local_now(account.company)
    for shift in shifts:
        if shift.end_date_time <= moment:
            continue  # it is a record of what happened, and who worked may not be there any more
        key = shift.role.area_id, shift.date
        if key not in openings:
            openings[key] = openings_of(shift.role.area, settings, shift.date)
        others = [other for other in by_employee[shift.employee_id] if other.id != shift.id and abs((other.date - shift.date).days) <= 1]
        problems = find_problems(shift.employee, shift.role, shift.start_date_time, shift.end_date_time, openings[key], (shift.employee_id, shift.date) in blocked, others, rules)
        # All of them: one that was accepted must not hide another one that came later.
        for detail in dict.fromkeys(detail for _, detail in problems):
            add(ERROR, detail, employee_id=shift.employee_id, name=shift.employee.name, shift_id=shift.id, start=shift.start_date_time, end=shift.end_date_time)

    for employee in {shift.employee_id: shift.employee for shift in shifts}.values():
        own = [shift for shift in by_employee[employee.id] if week_start <= shift.date < week_start + WEEK]
        lengths = [_minutes(shift) for shift in own]
        total, unpaid = sum(lengths), 0 if rules.breaks_paid else sum(break_minutes(length, employee.is_minor) for length in lengths)
        who = {"employee_id": employee.id, "name": employee.name}
        if total - unpaid > weekly_minutes(employee.monthly_hours):
            add(WARNING, "The employee works more than their contract", count=round((total - unpaid - weekly_minutes(employee.monthly_hours)) / 60, 1), **who)
        if total > min(rules.max_week_minutes, 40 * 60 if employee.is_minor else rules.max_week_minutes):
            add(WARNING, "The employee exceeds the weekly limit of hours", count=round(total / 60, 1), **who)
        if len({shift.date for shift in own}) > (5 if employee.is_minor else rules.max_days_per_week):
            add(WARNING, "The employee works too many days in the week", count=len(own), **who)
        # The rules are checked with the times on the clock. The nights it changes, what really passes is different.
        rest = max(rules.min_rest_minutes, MINOR_REST_MINUTES) if employee.is_minor else rules.min_rest_minutes
        in_order = sorted(by_employee[employee.id], key=lambda shift: shift.start_date_time)
        for before, shift in zip([None, *in_order], in_order):
            if shift not in own:
                continue
            where = {"shift_id": shift.id, "start": shift.start_date_time, "end": shift.end_date_time, **who}
            if elapsed_minutes(account.company, shift.start_date_time, shift.end_date_time) != _minutes(shift):
                add(WARNING, "The clocks change during the shift: it is one hour longer or shorter", **where)
            if before and elapsed_minutes(account.company, before.end_date_time, shift.start_date_time) < rest <= (shift.start_date_time - before.end_date_time).total_seconds() / 60:
                add(WARNING, "The clocks change before the shift: the rest is one hour shorter than it seems", **where)

    for shift in shifts:
        if shift.end_date_time > moment and shift.employee.leads and not shift.role.is_management:
            add(WARNING, "Somebody of management covers another role", employee_id=shift.employee_id, name=shift.employee.name, shift_id=shift.id, area=shift.role.area.name, start=shift.start_date_time, end=shift.end_date_time)

    midnight = datetime.combine(week_start, time())
    demands = build_areas(db, branch, week_start, [shift.id for shift in shifts], rules, to_plan=False)
    plan = [Assignment(s.employee_id, s.role.area_id, *((moment - midnight).total_seconds() / 60 for moment in (s.start_date_time, s.end_date_time))) for s in shifts]
    names = {area.id: area.name for area in branch.areas}
    management = {area_id for area_id, in db.query(Role.area_id).join(Role.area).filter(Area.branch_id == branch.id, Role.is_management)}
    last = None
    for area_id, start, end, count in uncovered(demands, rules, plan):
        if start >= 7 * MINUTES_PER_DAY:
            continue  # the night of Sunday is shown up to midnight
        if last and (last["area"], last["end"], last["count"]) == (names[area_id], midnight + timedelta(minutes=start), count):
            last["end"] = midnight + timedelta(minutes=end)
            continue
        add(WARNING, "There is less management than you asked for" if area_id in management else "There is less staff than the minimum", area=names[area_id], start=midnight + timedelta(minutes=start), end=midnight + timedelta(minutes=end), count=count)
        last = issues[-1]

    now = moment.date()
    if any(now <= change["date"] < now + timedelta(days=account.company.notice_days) for change in changes):
        add(WARNING, "Some shifts change with less notice than you set", count=account.company.notice_days)
    return sorted(issues, key=lambda issue: issue["level"] != ERROR)


def _below_contract(db: Session, account: Account, branch: Branch, week_start: date):
    """Who has fewer hours than their contract, those that are missing the most first. Whoever is away all week is left out."""
    week = (Shift.date >= week_start, Shift.date < week_start + WEEK)
    team = db.query(Employee).filter(Employee.branch_id == branch.id, Employee.is_active, Employee.monthly_hours > 0).all()
    ids = [employee.id for employee in team]
    worked, away = defaultdict(int), defaultdict(int)
    minors = {employee.id for employee in team if employee.is_minor}
    for employee_id, start, end in db.query(Shift.employee_id, Shift.start_date_time, Shift.end_date_time).filter(Shift.employee_id.in_(ids), *week):
        length = round((end - start).total_seconds() / 60)
        worked[employee_id] += length - (0 if account.company.rules.breaks_paid else break_minutes(length, employee_id in minors))
    for employee_id, in db.query(Lock.employee_id).filter(Lock.employee_id.in_(ids), Lock.locked_date >= week_start, Lock.locked_date < week_start + WEEK):
        away[employee_id] += 1
    missing = {employee.id: weekly_minutes(employee.monthly_hours) - worked[employee.id] for employee in team}
    return [
        {
            "employee_id": employee.id, "name": employee.name, "hours": round(worked[employee.id] / 60, 1),
            "contracted_hours": round(weekly_minutes(employee.monthly_hours) / 60, 1), "days_off": away[employee.id],
        }
        for employee in sorted(team, key=lambda person: (-missing[person.id], person.id)) if missing[employee.id] >= 60 and away[employee.id] < 7
    ]


def _week(db: Session, account: Account, branch: Branch, week_start: date):
    shifts = _draft(db, branch.id, week_start)
    current = _with_shifts(_versions(db, branch.id, week_start)).filter(ScheduleVersion.is_current).first()
    changes = compare(current.shifts if current else [], shifts, local_now(account.company))
    issues = _issues(db, account, branch, week_start, shifts, changes)
    return shifts, current, {
        "week_start": week_start, "revision": _revision(shifts, issues), "published": current, "shifts": len(shifts),
        "changes": changes, "issues": issues, "below_contract": _below_contract(db, account, branch, week_start) if shifts else [],
    }

def get_week(db: Session, account: Account, branch_id: int, week_start: date):
    branch = get_visible(db, account, Branch, branch_id)
    check_monday(week_start)
    return _week(db, account, branch, week_start)[2]


def publish(db: Session, account: Account, branch_id: int, week_start: date, revision: str, accept_issues: bool):
    get_visible(db, account, Branch, branch_id)
    check_monday(week_start)
    # Alone, so that nothing changes between what is checked and what is copied.
    branch = lock_branch(db, branch_id, to_generate=True)
    shifts, current, week = _week(db, account, branch, week_start)

    if week["revision"] != revision:
        raise CustomError(status.HTTP_409_CONFLICT, "The week changed after you reviewed it. Review it again")
    if not week["changes"] and (current or not shifts):
        raise CustomError(status.HTTP_409_CONFLICT, "There is nothing new to publish")
    errors = [issue["detail"] for issue in week["issues"] if issue["level"] == ERROR]
    if errors and not accept_issues:
        raise CustomError(status.HTTP_409_CONFLICT, "Some shifts break a rule. Fix them or confirm that you want to publish them")

    if current:
        current.is_current = False
        db.flush()
    counts = {kind: sum(change["kind"] == kind for change in week["changes"]) for kind in ("added", "changed", "removed")}
    last = _versions(db, branch_id, week_start).order_by(ScheduleVersion.number.desc()).first()
    # What was already worked keeps the break it had, although that person would have another one today: see `compare`.
    moment = local_now(account.company)
    had = {(old.employee_id, old.role_id, old.start_date_time, old.end_date_time): old.break_minutes for old in (current.shifts if current else ())}
    def break_of(shift):
        same = had.get((shift.employee_id, shift.role_id, shift.start_date_time, shift.end_date_time))
        return same if same is not None and shift.end_date_time <= moment else _break(shift)
    version = ScheduleVersion(
        branch_id=branch_id, week_start=week_start, number=last.number + 1 if last else 1, published_by_id=account.id, changes=counts,
        shifts=[
            PublishedShift(
                start_date_time=shift.start_date_time, end_date_time=shift.end_date_time, date=shift.date, break_minutes=break_of(shift),
                area_name=shift.role.area.name, role_name=shift.role.name or "", role_id=shift.role_id, employee_id=shift.employee_id,
            )
            for shift in shifts
        ],
    )
    db.add(version)
    db.flush()

    # What has already happened is corrected without telling anyone.
    dates = defaultdict(set)
    for change in week["changes"]:
        if change["date"] >= today(account.company):
            dates[change["employee_id"]].add(change["date"].isoformat())
    kind = "schedule_changed" if current else "schedule_published"
    notified = notify(db, kind, {employee_id: {"week_start": week_start.isoformat(), "dates": sorted(days)} for employee_id, days in dates.items()})
    record(
        db, account, "schedule.published", branch_id, week_start=week_start.isoformat(), number=version.number,
        accepted_errors=len(errors), notified=notified, **counts,
    )
    db.commit()
    return {"version": version, "notified": notified, "affected": len(dates)}


def restore(db: Session, account: Account, branch_id: int, week_start: date):
    """Leaves the working copy as it was published. What is no longer possible is left out and counted."""
    get_visible(db, account, Branch, branch_id)
    check_monday(week_start)
    lock_branch(db, branch_id, to_generate=True)
    current = _with_shifts(_versions(db, branch_id, week_start)).filter(ScheduleVersion.is_current).first()
    if not current:
        raise CustomError(status.HTTP_409_CONFLICT, "The week has never been published")

    pinned = {(shift.employee_id, shift.start_date_time) for shift in _draft(db, branch_id, week_start) if shift.is_pinned}
    for shift in _draft(db, branch_id, week_start):
        db.delete(shift)
    db.flush()
    busy = {(row.employee_id, row.date) for row in db.query(Shift.employee_id, Shift.date).filter(Shift.date >= week_start, Shift.date < week_start + WEEK, Shift.employee_id.in_({s.employee_id for s in current.shifts if s.employee_id}))}
    lost = 0
    for shift in current.shifts:
        employee = shift.employee
        possible = employee and employee.is_active and employee.branch_id == branch_id and shift.role_id in employee.role_ids
        # What was already worked stays, also if that person has left or changed jobs.
        was_worked = employee and shift.role_id and shift.end_date_time <= local_now(account.company)
        if not (possible or was_worked) or (shift.employee_id, shift.date) in busy:
            lost += 1
            continue
        db.add(Shift(
            employee_id=shift.employee_id, role_id=shift.role_id, start_date_time=shift.start_date_time, end_date_time=shift.end_date_time, date=shift.date,
            is_pinned=(shift.employee_id, shift.start_date_time) in pinned,
        ))
    record(db, account, "schedule.restored", branch_id, week_start=week_start.isoformat(), number=current.number, left_out=lost)
    db.commit()
    return {"left_out": lost}


def get_versions(db: Session, account: Account, branch_id: int, week_start: date):
    get_visible(db, account, Branch, branch_id)
    check_monday(week_start)
    return _versions(db, branch_id, week_start).order_by(ScheduleVersion.number.desc()).all()

def get_version(db: Session, account: Account, version_id: int):
    version = _with_shifts(visible(db, account, ScheduleVersion)).filter(ScheduleVersion.id == version_id).first()
    if not version:
        raise CustomError(status.HTTP_404_NOT_FOUND, "Version not found")
    previous = _with_shifts(_versions(db, version.branch_id, version.week_start)).filter(ScheduleVersion.number < version.number).order_by(ScheduleVersion.number.desc()).first()
    return {"version": version, "shifts": version.shifts, "changes": compare(previous.shifts if previous else [], version.shifts)}
