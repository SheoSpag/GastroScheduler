"""The hours that somebody was going to work and did not, because they were away: Lock.missed_minutes."""
from collections import defaultdict
from datetime import timedelta

from sqlalchemy.orm import Session, selectinload

from app.models import Account, CoverRequest, Employee, Lock, PublishedShift, ScheduleVersion, Shift, TimeEntry
from app.models.clock import REJECTED
from app.models.cover import FILLED
from app.models.lock_reason import LockReason
from app.utils.clock import elapsed_minutes, utcnow
from app.utils.shift_rules import break_minutes


def told_minutes(db: Session, account: Account, locks):
    """
    {(employee, date): what they had been told that they would work that day}. Without the break, if it is not paid.
    If somebody already covers it, the shift is not theirs any more: it is known by the request, while that
    shift is still there or whoever covers it is told to work that day. If it was taken out later, nobody was going to.
    """
    ids, dates, minutes = {lock.employee_id for lock in locks}, [lock.locked_date for lock in locks], defaultdict(int)
    shifts = db.query(PublishedShift).join(PublishedShift.version).filter(
        ScheduleVersion.is_current, PublishedShift.employee_id.in_(ids), PublishedShift.date.between(min(dates), max(dates)),
    )
    for shift in shifts:
        length = elapsed_minutes(account.company, shift.start_date_time, shift.end_date_time)
        minutes[shift.employee_id, shift.date] += length - (0 if account.company.breaks_paid else shift.break_minutes)
    covered = db.query(CoverRequest, Employee.is_minor).join(Employee, Employee.id == CoverRequest.absent_id).filter(
        CoverRequest.status == FILLED, CoverRequest.absent_id.in_(ids), CoverRequest.date.between(min(dates), max(dates)),
        CoverRequest.covered_by_id.is_(None)  # they have been deleted since: it cannot be known
        | db.query(Shift).filter(Shift.id == CoverRequest.shift_id, Shift.date == CoverRequest.date).exists()
        | db.query(PublishedShift).join(PublishedShift.version).filter(
            ScheduleVersion.is_current, PublishedShift.employee_id == CoverRequest.covered_by_id, PublishedShift.date == CoverRequest.date,
        ).exists(),
    )
    for request, is_minor in covered.order_by(CoverRequest.id.desc()):  # the last one of each day
        if (request.absent_id, request.date) not in minutes:
            length = elapsed_minutes(account.company, request.start_date_time, request.end_date_time)
            minutes[request.absent_id, request.date] = length - (0 if account.company.breaks_paid else break_minutes(length, is_minor))
    return minutes

def note_missed(db: Session, account: Account, locks):
    """
    Whoever is ill keeps the hours that they had been told they would work: they are paid as if they had. It is
    counted only once, when it is known that they are ill, because later that shift is given to somebody else.
    """
    sick = [lock for lock in locks if lock.lock_reason is LockReason.SICK and lock.missed_minutes is None]
    if sick:
        minutes = told_minutes(db, account, sick)
        for lock in sick:
            lock.missed_minutes = minutes.get((lock.employee_id, lock.locked_date))

def set_reason(lock: Lock, reason: LockReason):
    """An illness remembers why they were away before. Correcting it to something else leaves nothing of it."""
    if reason is lock.lock_reason:
        return
    if reason is not LockReason.SICK:
        lock.missed_minutes = lock.reason_before = None
    elif lock.missed_minutes is None:
        lock.reason_before = lock.lock_reason or LockReason.WISH
    lock.lock_reason = reason

def worked_minutes(entry: TimeEntry, end) -> int:
    """Without the breaks. Each part is rounded as it is shown, so that what is seen adds up."""
    rested = sum(((item.ended_at or end) - item.started_at for item in entry.breaks), timedelta())
    return max(0, round((end - entry.started_at).total_seconds() / 60) - round(rested.total_seconds() / 60))

def still_missed(db: Session, locks):
    """
    {id of the lock: minutes}, without what they did work that day: whoever goes home ill at noon has worked the
    morning, and missed only the rest. It is taken away when it is read, because those hours can still be corrected.
    Whoever is on holiday was not going to work, although the shift was still theirs.
    """
    locks = [lock for lock in locks if lock.missed_minutes and lock.lock_reason is not LockReason.VACATION]
    if not locks:
        return {}
    dates, worked, moment = [lock.locked_date for lock in locks], defaultdict(int), utcnow()
    entries = db.query(TimeEntry).filter(TimeEntry.employee_id.in_({lock.employee_id for lock in locks}), TimeEntry.date.between(min(dates), max(dates)), TimeEntry.review != REJECTED)
    for entry in entries.options(selectinload(TimeEntry.breaks)):
        end = entry.ended_at or (moment if entry.is_running else entry.started_at)
        worked[entry.employee_id, entry.date] += worked_minutes(entry, end)
    left = {lock.id: lock.missed_minutes - worked[lock.employee_id, lock.locked_date] for lock in locks}
    return {number: minutes for number, minutes in left.items() if minutes > 0}
