"""The hours that somebody was going to work and did not, because they were away: Lock.missed_minutes."""
from collections import defaultdict
from datetime import timedelta

from sqlalchemy.orm import Session, selectinload

from app.models import Account, Lock, PublishedShift, ScheduleVersion, TimeEntry
from app.models.clock import REJECTED
from app.models.lock_reason import LockReason
from app.utils.clock import utcnow


def told_minutes(db: Session, account: Account, locks):
    """{(employee, date): what they had been told that they would work that day}. Without the break, if it is not paid."""
    dates, minutes = [lock.locked_date for lock in locks], defaultdict(int)
    shifts = db.query(PublishedShift).join(PublishedShift.version).filter(
        ScheduleVersion.is_current, PublishedShift.employee_id.in_({lock.employee_id for lock in locks}), PublishedShift.date.between(min(dates), max(dates)),
    )
    for shift in shifts:
        length = round((shift.end_date_time - shift.start_date_time).total_seconds() / 60)
        minutes[shift.employee_id, shift.date] += length - (0 if account.company.breaks_paid else shift.break_minutes)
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

def still_missed(db: Session, locks):
    """
    {id of the lock: minutes}, without what they did work that day: whoever goes home ill at noon has worked the
    morning, and missed only the rest. It is taken away when it is read, because those hours can still be corrected.
    """
    locks = [lock for lock in locks if lock.missed_minutes]
    if not locks:
        return {}
    dates, worked, moment = [lock.locked_date for lock in locks], defaultdict(timedelta), utcnow()
    entries = db.query(TimeEntry).filter(TimeEntry.employee_id.in_({lock.employee_id for lock in locks}), TimeEntry.date.between(min(dates), max(dates)), TimeEntry.review != REJECTED)
    for entry in entries.options(selectinload(TimeEntry.breaks)):
        end = entry.ended_at or (moment if entry.is_running else entry.started_at)
        rested = sum(((item.ended_at or end) - item.started_at for item in entry.breaks), timedelta())
        worked[entry.employee_id, entry.date] += max(timedelta(), end - entry.started_at - rested)
    left = {lock.id: lock.missed_minutes - round(worked[lock.employee_id, lock.locked_date].total_seconds() / 60) for lock in locks}
    return {number: minutes for number, minutes in left.items() if minutes > 0}
