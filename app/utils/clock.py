"""What time it is. Moments are saved in UTC without an offset, and "today" is the date where the company is."""
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)

def today(company) -> date:
    return datetime.now(ZoneInfo(company.time_zone)).date()

def is_changing_clocks(company, day: date) -> bool:
    """Whether that day has 23 or 25 hours: rests and shifts of that night are not as long as they look."""
    zone = ZoneInfo(company.time_zone)
    return datetime(day.year, day.month, day.day, tzinfo=zone).utcoffset() != datetime(day.year, day.month, day.day, 23, tzinfo=zone).utcoffset()
