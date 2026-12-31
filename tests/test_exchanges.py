"""Whatever the quick search does to a plan, it must still be a plan: nobody missing and every rule met."""
from random import Random
from time import monotonic

import pytest

from app.utils.shift_rules import SchedulingRules
from services.scheduler import AreaDemand, Worker, _cost, _exchange, _missing_minutes, _with_the_needed_shifts, solve_week

HOUR, DAY = 60, 24 * 60


def _restaurant(seed):
    """Invented, with somebody who only works some days, somebody with two areas and somebody who worked on Sunday."""
    chance = Random(seed)
    areas = [
        AreaDemand(0, 1, 3, [(day * DAY + 10 * HOUR, day * DAY + 23 * HOUR) for day in range(6)], [], [(day * DAY + 19 * HOUR, day * DAY + 22 * HOUR, 2) for day in range(6)]),
        AreaDemand(1, 1, 2, [(day * DAY + 11 * HOUR, day * DAY + 26 * HOUR) for day in range(7)], [], []),
    ]
    workers = [
        Worker(
            number, chance.choice([20, 30, 40]) * HOUR, {0, 1} if number % 3 == 0 else {number % 2}, set(chance.sample(range(7), chance.choice([0, 1]))),
            [(-6 * HOUR, -HOUR)] if number == 2 else [],
        )
        for number in range(14)
    ]
    return areas, workers, SchedulingRules()

def _check(areas, workers, rules, plan):
    assert _missing_minutes(areas, rules, plan) == 0
    for worker in workers:
        shifts = sorted((item for item in plan if item.worker_id == worker.id), key=lambda item: item.start)
        days = [item.start // DAY for item in shifts]
        assert len(days) == len(set(days)) <= rules.max_days_per_week and not set(days) & worker.blocked_days
        assert sum(item.end - item.start for item in shifts) <= worker.contracted_minutes
        assert all(item.area_id in worker.area_ids and rules.min_shift_minutes <= item.end - item.start <= rules.max_shift_minutes for item in shifts)
        times = sorted([(item.start, item.end) for item in shifts] + worker.fixed_shifts)
        assert all(later[0] - earlier[1] >= rules.min_rest_minutes for earlier, later in zip(times, times[1:]))

@pytest.mark.parametrize("seed", range(6))
def test_the_week_meets_every_rule(seed):
    areas, workers, rules = _restaurant(seed)
    solution = solve_week(areas, workers, rules, improve_seconds=2)
    assert solution.status in ("optimal", "feasible")
    _check(areas, workers, rules, solution.assignments)

@pytest.mark.parametrize("seed", range(3))
def test_exchanging_never_makes_it_worse(seed):
    areas, workers, rules = _restaurant(seed)
    _, plan, bounds = _with_the_needed_shifts(areas, workers, rules, 10 ** 9)
    better = _exchange(areas, workers, rules, rules.slot_minutes, plan, bounds, seconds=0.3)
    _check(areas, workers, rules, better)
    assert _cost(areas, workers, rules, better) <= _cost(areas, workers, rules, plan)

def test_a_week_with_almost_no_room_does_not_take_minutes():
    """Handing out the last shifts moved others over and over: here it never ended."""
    blocked = {2: {4}, 3: {0, 5}, 7: {1, 5}, 10: {0, 6}, 13: {0, 1}, 14: {4, 5}, 15: {2, 3}, 16: {0}, 17: {0}, 18: {3, 5}, 19: {6}, 20: {2}, 25: {4}, 26: {3}, 27: {2}}
    areas = [AreaDemand(0, 8, 24, [(day * DAY + 12 * HOUR, day * DAY + 22 * HOUR) for day in range(7)], [], [])]
    workers = [Worker(number, 20 * HOUR, {0}, blocked.get(number, set()), []) for number in range(30)]
    began = monotonic()
    solution = solve_week(areas, workers, SchedulingRules())
    assert monotonic() - began < 40  # it takes one second, and some computers are slow
    _check(areas, workers, SchedulingRules(), solution.assignments)

def test_the_same_week_always_gets_the_same_hours():
    week = _restaurant(1)
    hours = {sum(item.end - item.start for item in solve_week(*week, improve_seconds=2).assignments) for _ in range(3)}
    assert len(hours) == 1
