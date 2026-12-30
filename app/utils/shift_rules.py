"""Scheduling rules shared by the weekly generator and by manually created shifts."""
from dataclasses import dataclass
from datetime import time

MINUTES_PER_DAY = 24 * 60


@dataclass(frozen=True)
class SchedulingRules:
    slot_minutes: int = 60
    fine_slot_minutes: int = 30  # used before concluding that a week cannot be covered
    min_shift_minutes: int = 4 * 60
    max_shift_minutes: int = 8 * 60
    min_rest_minutes: int = 11 * 60
    max_days_per_week: int = 6
    max_week_minutes: int = 48 * 60  # only a warning: the planner never exceeds the contract
    breaks_paid: bool = True  # otherwise they do not count for the contract


RULES = SchedulingRules()  # those of a company that has not changed them

# 16 or 17 years old (German JArbSchG, sections 8, 13 and 14, for restaurants). The planner leaves minors to a person.
MINOR_REST_MINUTES = 12 * 60
MINOR_SHIFT_MINUTES = 8 * 60
MINOR_EARLIEST, MINOR_LATEST = 6 * 60, 22 * 60


def _span(opening: time, closing: time):
    """Minutes from midnight. Equal times mean "no restriction"; closing earlier than opening crosses midnight."""
    if opening == closing:
        return None
    start = opening.hour * 60 + opening.minute
    end = closing.hour * 60 + closing.minute
    return start, end if end > start else end + MINUTES_PER_DAY


def open_intervals(area, settings_by_weekday, days, first_weekday=0):
    """
    When an area is open, as sorted (start, end) minutes counted from midnight of day 0.
    `days` are consecutive opening days relative to day 0, whose weekday is `first_weekday`.

    An area with its own hours is limited by the hours of the branch that day, if it has any.
    An area without them follows the branch. Neither having hours means open around the clock.
    Nothing opens on a day marked as closed, but the opening of the day before still ends at its time.
    """
    def is_closed(day):
        settings = settings_by_weekday.get((first_weekday + day) % 7)
        return bool(settings and settings.is_closed)

    def branch_span(day):
        settings = settings_by_weekday.get((first_weekday + day) % 7)
        return _span(settings.opening, settings.closing) if settings else None

    def absolute(day, span):
        return day * MINUTES_PER_DAY + span[0], day * MINUTES_PER_DAY + span[1]

    all_day = (0, MINUTES_PER_DAY)
    own = _span(area.opening_time, area.closing_time)
    intervals = []

    if own is None:
        # If a day opens before the previous one has closed, the later opening takes over.
        for day in days:
            if is_closed(day):
                continue
            start, end = absolute(day, branch_span(day) or all_day)
            if not is_closed(day + 1):
                next_start, _ = absolute(day + 1, branch_span(day + 1) or all_day)
                end = min(end, next_start)
            intervals.append((start, end))
        return intervals

    nearby = range(days[0] - 1, days[-1] + 3)
    branch = merge([absolute(day, branch_span(day)) for day in nearby if branch_span(day) and not is_closed(day)])
    for day in days:
        if is_closed(day):
            continue
        start, end = absolute(day, own)
        if not branch_span(day):
            intervals.append((start, end))
            continue
        for branch_start, branch_end in branch:
            if max(start, branch_start) < min(end, branch_end):
                intervals.append((max(start, branch_start), min(end, branch_end)))
    return intervals


def merge(intervals):
    """Joins intervals that touch or overlap."""
    merged = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged


def break_minutes(minutes: int, is_minor: bool = False) -> int:
    """The breaks that a shift must include (German ArbZG, section 4; for minors JArbSchG, section 11). They are part of its length."""
    if is_minor:
        return 60 if minutes > 6 * 60 else 30 if minutes > 4.5 * 60 else 0
    return 45 if minutes > 9 * 60 else 30 if minutes > 6 * 60 else 0


def weekly_minutes(monthly_hours: int) -> int:
    return monthly_hours * 60 * 12 // 52
