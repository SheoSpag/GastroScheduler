"""A first guess of how many people each hour needs. Nothing uses it until somebody looks at it and saves it."""
from math import ceil

from app.utils.shift_rules import MINUTES_PER_DAY

QUIET, NORMAL, BUSY = 1, 2, 3
MEALS = (12 * 60, 15 * 60), (19 * 60, 22 * 60)  # when lunch and dinner are at their busiest
MOST_STEPS = 3
SHORTEST_VALLEY = 120  # minutes. A shorter one between two rises is not worth a change of staff


def extra_staff(level: int, minimum: int, maximum: int) -> int:
    """How many people more than the minimum there are at the busiest moment of a day."""
    room = max(0, maximum - minimum)
    return {QUIET: room // 3, NORMAL: ceil(room / 2), BUSY: room}[level]


def propose_day(minimum: int, maximum: int, start: int, end: int, level: int, meals=MEALS):
    """
    The staff of one opening, as [(start, end, staff)] in minutes without the hours of the minimum. It goes up
    before each meal and down after it one step an hour, the first hour and the last one with the minimum.
    `meals`: when there is most work, in minutes from midnight of that day; after 24:00 they are of the next one.
    """
    extra = extra_staff(level, minimum, maximum)
    steps = min(extra, MOST_STEPS)
    midnight = start // MINUTES_PER_DAY * MINUTES_PER_DAY
    hours = [start, *range((start // 60 + 1) * 60, end, 60), end]
    above = [0] * (len(hours) - 1)
    for step in range(1, steps + 1):
        size = extra * step // steps  # how many people more there are from this step on
        for first, last in meals:
            opens = max(midnight + first + (step - steps) * 60, start + step * 60)
            closes = min(midnight + last + (steps - step) * 60, end - step * 60)
            for index, (a, b) in enumerate(zip(hours, hours[1:])):
                if opens <= a and b <= closes:
                    above[index] = max(above[index], size)

    # Between lunch and dinner there may be a valley, but not one of an hour.
    runs = _runs(hours, above)
    for before, valley, after in zip(runs, runs[1:], runs[2:]):
        if valley[2] < min(before[2], after[2]) and valley[1] - valley[0] < SHORTEST_VALLEY:
            for index, moment in enumerate(hours[:-1]):
                if valley[0] <= moment < valley[1]:
                    above[index] = min(before[2], after[2])
    return [(a, b, minimum + count) for a, b, count in _runs(hours, above) if count]


def _runs(hours, counts):
    runs = []
    for start, end, count in zip(hours, hours[1:], counts):
        if runs and runs[-1][2] == count:
            runs[-1] = (runs[-1][0], end, count)
        else:
            runs.append((start, end, count))
    return runs
