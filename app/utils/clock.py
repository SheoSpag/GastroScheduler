"""What time it is. Moments are saved in UTC without an offset, and "today" is the date where the company is."""
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)

def today(company) -> date:
    return datetime.now(ZoneInfo(company.time_zone)).date()

def now(company) -> datetime:
    """What a clock on the wall of the company shows, as shifts are saved."""
    return datetime.now(ZoneInfo(company.time_zone)).replace(tzinfo=None)

def elapsed_minutes(company, start: datetime, end: datetime) -> int:
    """What really passes between two local times. Twice a year it is one hour less or more than it seems."""
    zone = ZoneInfo(company.time_zone)
    return round((end.replace(tzinfo=zone).astimezone(timezone.utc) - start.replace(tzinfo=zone).astimezone(timezone.utc)).total_seconds() / 60)

def to_local(company, moment: datetime) -> datetime:
    """From UTC to what a clock on the wall of the company showed."""
    return moment.replace(tzinfo=timezone.utc).astimezone(ZoneInfo(company.time_zone)).replace(tzinfo=None)

def to_utc(company, moment: datetime) -> datetime:
    return moment.replace(tzinfo=ZoneInfo(company.time_zone)).astimezone(timezone.utc).replace(tzinfo=None)
