"""
The time clock: when each person really worked. Whoever arrives has to be at the branch, which is known by the
network they use or by where their telephone says it is. That place is compared and forgotten: it is never saved,
nor written in the log. When it cannot be known, they can ask for it and a manager has to approve it.
"""
from datetime import date, datetime, timedelta
from ipaddress import ip_network
from math import asin, cos, radians, sin, sqrt

from fastapi import status
from sqlalchemy.orm import Session, joinedload, selectinload

from app.auth.scope import get_visible, lock_row, visible
from app.config import settings
from app.crud.audit import record
from app.crud.branch import MAX_SHIFT_DAYS
from app.crud.missed import still_missed, worked_minutes
from app.crud.notification import notify
from app.db.errors import commit_unique
from app.exceptions.customError import CustomError
from app.models import Account, Branch, CoverRequest, Employee, Lock, PublishedShift, ScheduleVersion, TimeBreak, TimeEntry
from app.models.clock import BY_MANAGER, FINE, LOCATION, NETWORK, NOTHING, PENDING, REJECTED
from app.models.cover import FILLED
from app.schemas.clock import MAX_BREAKS, ClockSettings, Position, TimeEntryCreate, TimeEntryUpdate
from app.utils.clock import now as local_now, to_local, to_utc, utcnow
from app.utils.shift_rules import break_minutes

EARTH = 6_371_000  # metres
# A telephone says how far off it may be. Up to here it counts in favour of whoever is arriving.
BENEFIT = 30
WORST_ACCURACY = 200
EARLY = timedelta(hours=2)  # how long before a shift somebody can start it
FORGOTTEN = timedelta(hours=16)  # nobody works this long: they left without saying it
MAX_ENTRY = timedelta(hours=24)
LATE, LONG = timedelta(hours=3), timedelta(hours=12)  # after the end of the shift, or in all: they may have forgotten to say it
REAL_BREAK = 15  # minutes. A shorter one is not a break for the law (in Germany, ArbZG 4)
MAX_AHEAD = timedelta(minutes=5)
MAX_STARTS = 20  # in a day
JUST_LEFT = timedelta(hours=12)  # how long they are told that they already left, and not asked whether they have arrived

RUNNING = "You have already started working"
NOT_RUNNING = "You have not started working"


def distance(latitude: float, longitude: float, other_latitude: float, other_longitude: float) -> float:
    """Metres between two places."""
    a, b = radians(latitude), radians(other_latitude)
    half = sin((b - a) / 2) ** 2 + cos(a) * cos(b) * sin(radians(other_longitude - longitude) / 2) ** 2
    return 2 * EARTH * asin(sqrt(min(1, half)))

def _proof(branch: Branch, position: Position, address: str) -> str:
    """How it is known that they are there, or an error that says why it is not."""
    if address in (branch.clock_networks or []):
        return NETWORK
    if position.ask:
        return NOTHING
    if branch.latitude is None:
        raise CustomError(status.HTTP_409_CONFLICT, "You are not on the network of the branch")
    if position.latitude is None or position.longitude is None:
        raise CustomError(status.HTTP_409_CONFLICT, "Your location is needed to know that you are at the branch")
    if position.accuracy > max(WORST_ACCURACY, branch.clock_radius):
        raise CustomError(status.HTTP_409_CONFLICT, "Your telephone does not know well enough where it is")
    away = distance(position.latitude, position.longitude, branch.latitude, branch.longitude)
    if away - min(position.accuracy, BENEFIT) > branch.clock_radius:
        raise CustomError(status.HTTP_409_CONFLICT, {"message": "You are too far from the branch", "metres": round(away, -1)})
    return LOCATION


# The settings of a branch

def get_clock(db: Session, account: Account, branch_id: int, address: str):
    return _settings(get_visible(db, account, Branch, branch_id), address)

def _settings(branch: Branch, address: str):
    return {
        "enabled": branch.clock_enabled, "latitude": branch.latitude, "longitude": branch.longitude, "radius": branch.clock_radius,
        "networks": branch.clock_networks or [], "your_network": address if _is_useful(address) else None,
    }

def _is_useful(address: str) -> bool:
    """An address that many different places can have proves nothing. Only while developing it can be one of a local network."""
    try:
        return not settings.production or ip_network(address).is_global
    except ValueError:
        return False

def update_clock(db: Session, account: Account, branch_id: int, data: ClockSettings, address: str):
    branch = lock_row(db, get_visible(db, account, Branch, branch_id))
    if (data.latitude is None) != (data.longitude is None):
        raise CustomError(status.HTTP_422_UNPROCESSABLE_CONTENT, "A place needs its latitude and its longitude")
    if data.enabled and data.latitude is None and not data.networks:
        raise CustomError(status.HTTP_422_UNPROCESSABLE_CONTENT, "Say first where the branch is, or which its network is")
    # Only the one that is being used now can be added: nobody writes these by hand.
    if set(data.networks) - set(branch.clock_networks or []) - ({address} if _is_useful(address) else set()):
        raise CustomError(status.HTTP_422_UNPROCESSABLE_CONTENT, "Only the network you are using now can be added")
    branch.clock_enabled, branch.clock_radius = data.enabled, data.radius
    branch.latitude, branch.longitude = data.latitude, data.longitude
    branch.clock_networks = list(dict.fromkeys(data.networks))
    record(db, account, "clock.updated", branch_id, enabled=data.enabled, radius=data.radius, by_location=data.latitude is not None, networks=len(data.networks))
    db.commit()
    return _settings(branch, address)


# What an employee does. Nothing here takes the id of an employee.

def _running(db: Session, employee_id: int):
    return db.query(TimeEntry).filter(TimeEntry.employee_id == employee_id, TimeEntry.is_running).options(selectinload(TimeEntry.breaks)).first()

def _forget(entry: TimeEntry):
    """They never said that they left. When it was is for a manager to say."""
    entry.is_running, entry.review = False, PENDING
    entry.version += 1
    if entry.breaks and entry.breaks[-1].ended_at is None:
        entry.breaks.pop()

def close_forgotten(db: Session):
    for entry in db.query(TimeEntry).filter(TimeEntry.is_running, TimeEntry.started_at < utcnow() - FORGOTTEN).with_for_update(skip_locked=True):
        _forget(entry)

def _next_shift(db: Session, account: Account):
    """The published shift that they would be starting now."""
    moment = local_now(account.company)
    return db.query(PublishedShift).join(PublishedShift.version).filter(
        ScheduleVersion.is_current, PublishedShift.employee_id == account.employee_id,
        PublishedShift.start_date_time <= moment + EARLY, PublishedShift.end_date_time > moment,
    ).order_by(PublishedShift.start_date_time).first()

def _works_later_today(db: Session, account: Account) -> bool:
    moment = local_now(account.company)
    return db.query(PublishedShift).join(PublishedShift.version).filter(
        ScheduleVersion.is_current, PublishedShift.employee_id == account.employee_id, PublishedShift.date == moment.date(), PublishedShift.start_date_time > moment,
    ).first() is not None

def _just_ended(db: Session, account: Account):
    ended = db.query(TimeEntry).filter(TimeEntry.employee_id == account.employee_id, TimeEntry.review != REJECTED, TimeEntry.ended_at > utcnow() - JUST_LEFT)
    return ended.order_by(TimeEntry.ended_at.desc()).first()

def _open_entry(db: Session, account: Account):
    """The one that is running, without those that were forgotten. The row of the employee must be locked."""
    entry = _running(db, account.employee_id)
    if entry and entry.started_at < utcnow() - FORGOTTEN:
        _forget(entry)
        db.flush()
        return None
    return entry

def get_own_clock(db: Session, account: Account):
    entry = _running(db, account.employee_id)
    if entry and entry.started_at < utcnow() - FORGOTTEN:
        entry = None
    branch = entry.branch if entry else account.employee.branch  # whoever changes branch halfway leaves where they started
    shift = None if entry else _next_shift(db, account)
    is_early = not entry and not shift and _works_later_today(db, account)
    last = None if entry or is_early else _just_ended(db, account)
    if last and shift and shift.start_date_time != last.planned_start:
        last = None  # this is another shift
    return {
        "enabled": branch.clock_enabled, "by_location": branch.latitude is not None, "by_network": bool(branch.clock_networks), "now": local_now(account.company),
        "entry": entry and describe(entry, account.company),
        "shift": shift and {"start_date_time": shift.start_date_time, "end_date_time": shift.end_date_time, "area": shift.area_name, "role": shift.role_name},
        "is_early": is_early,
        "last": last and {"started_at": to_local(account.company, last.started_at), "ended_at": to_local(account.company, last.ended_at)},
    }

def _with_the_clock(db: Session, account: Account):
    if not account.employee.branch.clock_enabled:
        raise CustomError(status.HTTP_409_CONFLICT, "The time clock is not in use in this branch")
    if not account.employee.is_active:
        raise CustomError(status.HTTP_409_CONFLICT, "The employee is not active")
    lock_row(db, account.employee)  # two at once would not see each other

def start_work(db: Session, account: Account, position: Position, address: str):
    _with_the_clock(db, account)
    if _open_entry(db, account):
        raise CustomError(status.HTTP_409_CONFLICT, RUNNING)
    branch, shift, moment = account.employee.branch, _next_shift(db, account), utcnow()
    if db.query(TimeEntry).filter(TimeEntry.employee_id == account.employee_id, TimeEntry.started_at > moment - timedelta(days=1)).count() >= MAX_STARTS:
        raise CustomError(status.HTTP_409_CONFLICT, "You have already started many times today")
    proof = _proof(branch, position, address)
    entry = TimeEntry(
        employee_id=account.employee_id, branch_id=branch.id, started_at=moment, start_proof=proof,
        date=shift.date if shift else to_local(account.company, moment).date(),
        planned_start=shift and shift.start_date_time, planned_end=shift and shift.end_date_time,
        review=FINE if shift and proof != NOTHING else PENDING,
    )
    db.add(entry)
    db.flush()
    record(db, account, "time.started", account.employee_id, entry_id=entry.id)
    commit_unique(db, RUNNING)
    return get_own_clock(db, account)

def _own_running(db: Session, account: Account):
    lock_row(db, account.employee)
    entry = _open_entry(db, account)
    if not entry:
        db.commit()  # it may have been closed just now
        raise CustomError(status.HTTP_409_CONFLICT, NOT_RUNNING)
    return entry

def start_break(db: Session, account: Account):
    entry = _own_running(db, account)
    if entry.breaks and entry.breaks[-1].ended_at is None:
        raise CustomError(status.HTTP_409_CONFLICT, "You are already on a break")
    if len(entry.breaks) >= MAX_BREAKS:
        raise CustomError(status.HTTP_409_CONFLICT, "There are too many breaks in this day")
    entry.breaks.append(TimeBreak(started_at=utcnow()))
    return _changed(db, account, entry, "time.break_started")

def end_break(db: Session, account: Account):
    entry = _own_running(db, account)
    if not entry.breaks or entry.breaks[-1].ended_at is not None:
        raise CustomError(status.HTTP_409_CONFLICT, "You are not on a break")
    entry.breaks[-1].ended_at = utcnow()
    return _changed(db, account, entry, "time.break_ended")

def end_work(db: Session, account: Account, position: Position, address: str):
    entry = _own_running(db, account)
    proof = _proof(entry.branch, position, address)
    entry.ended_at, entry.is_running, entry.end_proof = utcnow(), False, proof
    if entry.breaks and entry.breaks[-1].ended_at is None:
        entry.breaks[-1].ended_at = entry.ended_at
    is_odd = entry.ended_at - entry.started_at > LONG or (entry.planned_end and to_local(account.company, entry.ended_at) > entry.planned_end + LATE)
    if proof == NOTHING or is_odd or _overlaps(db, entry):
        entry.review = PENDING
    return {**_changed(db, account, entry, "time.ended"), "has_to_be_approved": entry.review == PENDING}

def _changed(db: Session, account: Account, entry: TimeEntry, action: str):
    entry.version += 1
    record(db, account, action, account.employee_id, entry_id=entry.id)
    db.commit()
    return get_own_clock(db, account)

def get_own_time(db: Session, account: Account, first: date, last: date):
    check_range(first, last)
    entries = db.query(TimeEntry).filter(TimeEntry.employee_id == account.employee_id, TimeEntry.date >= first, TimeEntry.date <= last)
    return _described(entries, account.company)


# What a manager does

def check_range(first: date, last: date):
    if last < first:
        raise CustomError(status.HTTP_422_UNPROCESSABLE_CONTENT, "The end of the range must not be before its start")
    if (last - first).days >= MAX_SHIFT_DAYS:
        raise CustomError(status.HTTP_422_UNPROCESSABLE_CONTENT, f"The range cannot be longer than {MAX_SHIFT_DAYS} days")

def describe(entry: TimeEntry, company):
    """In local time, as the shifts. The minutes are what really passed, also the nights when the clocks change."""
    breaks = [{"started_at": to_local(company, item.started_at), "ended_at": item.ended_at and to_local(company, item.ended_at)} for item in entry.breaks]
    rested = sum(((item.ended_at - item.started_at) for item in entry.breaks if item.ended_at), timedelta())
    present = _minutes(entry.ended_at - entry.started_at) if entry.ended_at else None
    real_breaks = sum(length for item in entry.breaks if item.ended_at and (length := _minutes(item.ended_at - item.started_at)) >= REAL_BREAK)
    return {
        "id": entry.id, "employee_id": entry.employee_id, "date": entry.date, "version": entry.version, "is_running": entry.is_running,
        "started_at": to_local(company, entry.started_at), "ended_at": entry.ended_at and to_local(company, entry.ended_at), "breaks": breaks,
        "minutes": present and worked_minutes(entry, entry.ended_at), "break_minutes": _minutes(rested),
        "missing_break": present is not None and real_breaks < break_minutes(present, entry.employee.is_minor),
        "planned_start": entry.planned_start, "planned_end": entry.planned_end, "start_proof": entry.start_proof, "end_proof": entry.end_proof,
        "review": entry.review, "note": entry.note,
    }

def _minutes(length: timedelta) -> int:
    return round(length.total_seconds() / 60)

def _described(query, company):
    options = selectinload(TimeEntry.breaks), joinedload(TimeEntry.employee)
    return [describe(entry, company) for entry in query.options(*options).order_by(TimeEntry.started_at, TimeEntry.id)]

def get_branch_time(db: Session, account: Account, branch_id: int, first: date, last: date, open_only: bool = False):
    """What everybody worked, and the hours that somebody was going to work and did not because they were away."""
    get_visible(db, account, Branch, branch_id)
    check_range(first, last)
    entries = visible(db, account, TimeEntry).filter(Branch.id == branch_id, TimeEntry.date >= first, TimeEntry.date <= last)
    if open_only:
        entries = entries.filter((TimeEntry.review == PENDING) | TimeEntry.is_running)
        return {"entries": _described(entries, account.company), "missed": [], "waiting": count_waiting(db, account, branch_id)}
    missed = visible(db, account, Lock).filter(Branch.id == branch_id, Lock.locked_date >= first, Lock.locked_date <= last, Lock.missed_minutes.is_not(None)).order_by(Lock.locked_date, Lock.id).all()
    left = still_missed(db, missed)
    return {
        "entries": _described(entries, account.company),
        "missed": [{"employee_id": lock.employee_id, "date": lock.locked_date, "minutes": left[lock.id], "lock_reason": lock.lock_reason} for lock in missed if lock.id in left],
        "waiting": count_waiting(db, account, branch_id),
    }

def count_waiting(db: Session, account: Account, branch_id: int) -> int:
    return visible(db, account, TimeEntry).filter(Branch.id == branch_id, TimeEntry.review == PENDING, TimeEntry.is_running.is_(False)).count()

def _set_times(company, entry: TimeEntry, start: datetime | None, end: datetime | None, breaks):
    if start:
        entry.started_at, entry.start_proof = to_utc(company, start), BY_MANAGER
    if end:
        entry.ended_at, entry.end_proof, entry.is_running = to_utc(company, end), BY_MANAGER, False
    if breaks is not None:
        entry.breaks = [TimeBreak(started_at=to_utc(company, item.started_at), ended_at=to_utc(company, item.ended_at)) for item in breaks]
    elif end and entry.breaks and entry.breaks[-1].ended_at is None:
        if entry.breaks[-1].started_at < entry.ended_at:
            entry.breaks[-1].ended_at = entry.ended_at
        else:  # they said that it was a break, and it was their leave
            entry.breaks.pop()

    latest = entry.ended_at or utcnow() + MAX_AHEAD
    if entry.started_at >= latest or latest - entry.started_at > MAX_ENTRY + (MAX_AHEAD if not entry.ended_at else timedelta()):
        raise CustomError(status.HTTP_422_UNPROCESSABLE_CONTENT, "It must end after it starts, and not more than 24 hours later")
    if latest > utcnow() + MAX_AHEAD:
        raise CustomError(status.HTTP_422_UNPROCESSABLE_CONTENT, "What has not happened yet cannot be saved")
    before = entry.started_at
    for item in entry.breaks:
        if not before <= item.started_at <= (item.ended_at or latest) <= latest:
            raise CustomError(status.HTTP_422_UNPROCESSABLE_CONTENT, "Breaks must be inside the time worked, one after another")
        before = item.ended_at or latest

def _overlaps(db: Session, entry: TimeEntry) -> bool:
    """Nobody is twice at work at the same time."""
    others = db.query(TimeEntry).filter(TimeEntry.employee_id == entry.employee_id, TimeEntry.id != entry.id, TimeEntry.review != REJECTED)
    others = others.filter(TimeEntry.started_at < (entry.ended_at or utcnow()), TimeEntry.started_at > entry.started_at - MAX_ENTRY)
    return any((other.ended_at or (utcnow() if other.is_running else other.started_at)) > entry.started_at for other in others)

def _check_free(db: Session, entry: TimeEntry):
    if _overlaps(db, entry):
        raise CustomError(status.HTTP_409_CONFLICT, "That person already has hours saved at that time")

def _in_audit(company, entry: TimeEntry):
    times = {"start": to_local(company, entry.started_at).isoformat(timespec="minutes"), "end": entry.ended_at and to_local(company, entry.ended_at).isoformat(timespec="minutes")}
    return {**times, "breaks": _minutes(sum(((item.ended_at - item.started_at) for item in entry.breaks if item.ended_at), timedelta())), "review": entry.review}

def _set_plan(db: Session, entry: TimeEntry, start: datetime, end: datetime):
    """What they were going to work then, although somebody covers it since they went home ill. In local time."""
    shift = db.query(PublishedShift).join(PublishedShift.version).filter(
        ScheduleVersion.is_current, PublishedShift.employee_id == entry.employee_id, PublishedShift.start_date_time < end, PublishedShift.end_date_time > start,
    ).order_by(PublishedShift.start_date_time).first()
    shift = shift or db.query(CoverRequest).filter(
        CoverRequest.status == FILLED, CoverRequest.absent_id == entry.employee_id, CoverRequest.start_date_time < end, CoverRequest.end_date_time > start,
    ).order_by(CoverRequest.id.desc()).first()
    entry.date = shift.date if shift else start.date()
    entry.planned_start, entry.planned_end = shift and shift.start_date_time, shift and shift.end_date_time

def create_time(db: Session, account: Account, branch_id: int, data: TimeEntryCreate):
    """For who could not mark it. It is approved, because a manager writes it."""
    get_visible(db, account, Branch, branch_id)
    employee = get_visible(db, account, Employee, data.employee_id)
    if employee.branch_id != branch_id:
        raise CustomError(status.HTTP_409_CONFLICT, "The employee is of another branch")
    lock_row(db, employee)
    entry = TimeEntry(
        employee_id=employee.id, branch_id=branch_id, is_running=False, start_proof=BY_MANAGER,
        review=FINE, approved_at=utcnow(), approved_by_id=account.id, note=data.note or None,
    )
    _set_plan(db, entry, data.started_at, data.ended_at)
    _set_times(account.company, entry, data.started_at, data.ended_at, data.breaks)
    _check_free(db, entry)
    entry.employee = employee
    db.add(entry)
    db.flush()
    record(db, account, "time.created", employee.id, entry_id=entry.id, after=_in_audit(account.company, entry))
    notify(db, "time_changed", {employee.id: {"date": entry.date.isoformat()}}, by_mail=False)
    db.commit()
    return describe(entry, account.company)

def update_time(db: Session, account: Account, entry_id: int, data: TimeEntryUpdate):
    """
    Correcting it, approving it or rejecting it. Whoever writes the hours approves them; a note alone decides
    nothing. The person is told if what they had marked changes, or if it stops counting or counts again.
    """
    entry = get_visible(db, account, TimeEntry, entry_id)
    lock_row(db, entry.employee)
    entry = lock_row(db, entry)
    if data.version != entry.version:
        raise CustomError(status.HTTP_409_CONFLICT, "Someone else has just changed this. Reload and try again")
    before = _in_audit(account.company, entry)
    if "note" in data.model_fields_set:
        entry.note = data.note or None
    has_times = bool(data.started_at or data.ended_at or data.breaks is not None)
    if has_times:
        day = to_local(account.company, entry.started_at).date()
        _set_times(account.company, entry, data.started_at, data.ended_at, data.breaks)
        if data.started_at and data.started_at.date() != day:
            _set_plan(db, entry, data.started_at, to_local(account.company, entry.ended_at or utcnow()))
    if data.review == REJECTED:
        entry.review, entry.is_running = REJECTED, False
    elif data.review or has_times:
        if not entry.is_running and not entry.ended_at:
            raise CustomError(status.HTTP_422_UNPROCESSABLE_CONTENT, "Say first when that person left")
        _check_free(db, entry)
        entry.review = FINE
    if data.review or has_times:
        entry.approved_at, entry.approved_by_id = utcnow(), account.id
    entry.version += 1
    after = _in_audit(account.company, entry)
    record(db, account, "time.updated", entry.employee_id, entry_id=entry.id, before=before, after=after)
    if any(before[key] != after[key] for key in ("start", "end", "breaks")) or (after["review"] == REJECTED) != (before["review"] == REJECTED):
        notify(db, "time_changed", {entry.employee_id: {"date": entry.date.isoformat()}}, by_mail=False)
    db.commit()
    return describe(entry, account.company)
