"""What the planner looks for once everything is covered: the fewest hours, who gets them and what each person prefers."""
from collections import defaultdict

import pytest

from app.utils.demand import BUSY, NORMAL, QUIET, propose_day
from app.utils.shift_rules import MINUTES_PER_DAY as DAY, RULES
from services.scheduler import solve_week, uncovered
from tests.test_scheduler import H, area, assert_valid, worker


def with_peaks(area, *peaks, days=range(7)):
    area.peaks = [(day * DAY + start * H, day * DAY + end * H, staff) for day in days for start, end, staff in peaks]
    return area


def hours_of(solution):
    hours = defaultdict(float)
    for item in solution.assignments:
        hours[item.worker_id] += (item.end - item.start) / H
    return hours


def curve(solution, day, start, end, area_id=1):
    """How many people there are at each hour."""
    return [sum(s.area_id == area_id and s.start <= day * DAY + hour * H < s.end for s in solution.assignments) for hour in range(start, end)]


def solved(areas, workers, **times):
    solution = solve_week(areas, workers, RULES, **times)
    assert solution.status in ("optimal", "feasible")
    assert_valid(solution, [item for item in areas if not item.gives_way], [w for w in workers if not any(item.gives_way for item in areas)])
    return solution


def test_a_quiet_area_has_one_person_all_day():
    # Before, seven people took turns until each one had completed their contract.
    areas = [area(max_staff=3, window=(11 * H, 23 * H))]
    solution = solved(areas, [worker(number, hours=30) for number in range(1, 5)])
    assert solution.status == "optimal"
    assert all(curve(solution, day, 11, 23) == [1] * 12 for day in range(7))
    assert sorted(hours_of(solution).values()) == pytest.approx([21] * 4, abs=3)


def test_two_rises_without_a_valley_or_a_peak_of_an_hour():
    areas = [with_peaks(area(max_staff=4, window=(11 * H, 23 * H)), (12, 15, 2), (19, 22, 2))]
    solution = solved(areas, [worker(number, hours=39) for number in (1, 2, 3)] + [worker(number, hours=20) for number in (4, 5, 6, 7)])
    # Twelve hours and two rises of three, which take a shift of four at least.
    assert sum(hours_of(solution).values()) <= 7 * 20
    for day in range(7):
        staff = curve(solution, day, 11, 23)
        changes = [b - a for a, b in zip(staff, staff[1:]) if a != b]
        assert max(staff) == 2 and len(changes) <= 4, staff


def test_the_larger_contract_goes_first():
    areas = [area(max_staff=1, window=(11 * H, 19 * H))]
    solution = solved(areas, [worker(1, hours=20), worker(2, hours=40), worker(3, hours=20), worker(4, hours=40)])
    hours = hours_of(solution)
    assert sum(hours.values()) == 56
    assert min(hours[2], hours[4]) / 40 >= max(hours[1], hours[3]) / 20


def test_a_contract_is_a_maximum():
    solution = solved([area(max_staff=1, window=(11 * H, 19 * H))], [worker(1, hours=40), worker(2, hours=20)])
    assert hours_of(solution) == {1: 40, 2: 16}


def test_pinned_shifts_are_hours_of_the_contract():
    # Somebody who already has two days is given fewer than somebody else with the same contract.
    pinned = [(10 * H, 18 * H), (DAY + 10 * H, DAY + 18 * H)]
    busy = worker(1, hours=40, blocked_days={0, 1}, fixed_shifts=pinned)
    solution = solved([area(max_staff=1, days=range(2, 7))], [busy, worker(2, hours=40, blocked_days={0, 1})])
    assert hours_of(solution)[2] > hours_of(solution)[1]


def test_each_one_in_the_area_they_prefer():
    """One knows pasta, pizza and salads and prefers pasta; the other knows pasta and salads and prefers salads."""
    pasta, pizza, salads = (area(number, min_staff=staff, max_staff=1, window=(17 * H, 23 * H), days=range(5)) for number, staff in ((1, 1), (2, 0), (3, 1)))
    solution = solved([pasta, pizza, salads], [worker(1, areas=(1, 2, 3), preferred_areas={1}), worker(2, areas=(1, 3), preferred_areas={3})])
    assert {(item.worker_id, item.area_id) for item in solution.assignments} == {(1, 1), (2, 3)}


def test_a_preference_gives_way_to_the_demand():
    pasta, salads = (area(number, max_staff=1, window=(17 * H, 23 * H), days=range(5)) for number in (1, 2))
    solution = solved([pasta, salads], [worker(1, areas=(1, 2), preferred_areas={1}), worker(2, areas=(1,))])
    assert {(item.worker_id, item.area_id) for item in solution.assignments} == {(1, 2), (2, 1)}


def test_the_days_and_the_part_of_the_day_that_they_prefer():
    areas = [area(max_staff=1, window=(10 * H, 22 * H), days=range(6))]
    workers = [worker(1, preferred_band="morning"), worker(2, preferred_band="evening"), worker(3, blocked_days=set(range(7)))]
    solution = solved(areas, workers)
    bands = {(item.worker_id, item.start % DAY < 15 * H) for item in solution.assignments}
    assert bands == {(1, True), (2, False)}

    areas = [area(max_staff=1, days=range(6))]
    solution = solved(areas, [worker(1, preferred_days={0, 1, 2}), worker(2, preferred_days={3, 4, 5})])
    assert {item.worker_id for item in solution.assignments if item.day < 3} == {1}
    assert {item.worker_id for item in solution.assignments if item.day >= 3} == {2}


def management(id=9, **kwargs):
    demand = area(id, **{"max_staff": 2, **kwargs})
    demand.gives_way = True
    return demand


def lead(id, **kwargs):
    return worker(id, **{"areas": (1, 9), "avoided_areas": {1}, "preferred_areas": {9}, **kwargs})


def test_management_stays_in_its_role_while_the_others_are_enough():
    areas = [area(max_staff=2), management()]
    solution = solved(areas, [lead(1), worker(2), worker(3)])
    assert {item.area_id for item in solution.assignments if item.worker_id == 1} == {9}
    # The minimum of management takes the hours that it needs, up to the contract.
    assert hours_of(solution)[1] == 40


def test_management_covers_somebody_else_only_where_nobody_is_left():
    areas = [area(max_staff=2), management()]
    solution = solved(areas, [lead(1), worker(2, blocked_days={2}), worker(3, hours=16, blocked_days={2})])
    assert [item.day for item in solution.assignments if (item.worker_id, item.area_id) == (1, 1)] == [2]
    assert not list(uncovered(areas[:1], RULES, solution.assignments))


def test_a_week_without_management_is_planned_anyway():
    areas = [area(max_staff=2), management(days=[1, 2])]
    solution = solved(areas, [lead(1, blocked_days={2}), worker(2), worker(3)])
    missing = {start // DAY for _, start, _, _ in uncovered(areas, RULES, solution.assignments)}
    assert missing == {2}


def test_management_only_at_certain_hours():
    boss = with_peaks(management(min_staff=0, window=(10 * H, 22 * H)), (18, 22, 1), days=(4, 5))
    solution = solved([area(max_staff=2), boss], [lead(1), worker(2), worker(3)])
    assert {(item.day, item.start % DAY // H, item.end % DAY // H) for item in solution.assignments if item.area_id == 9} == {(4, 18, 22), (5, 18, 22)}


def test_somebody_without_a_preference_does_both():
    areas = [area(max_staff=1, days=range(3)), management(max_staff=1, days=range(3, 6))]
    solution = solved(areas, [worker(1, hours=48, areas=(1, 9))])
    assert {(item.area_id, item.day) for item in solution.assignments} == {(1, 0), (1, 1), (1, 2), (9, 3), (9, 4), (9, 5)}


def test_a_large_team_keeps_the_hours_down_and_shares_them():
    areas = [with_peaks(area(number, 1, 5, window=(10 * H, 24 * H)), (12, 15, 2), (19, 23, 3)) for number in (1, 2, 3)]
    workers = [worker(number, hours=(40, 30, 20)[number % 3], areas=((1,), (2,), (3,), (1, 2), (2, 3))[number % 5]) for number in range(1, 31)]
    demand = 3 * 7 * (14 + 3 + 2 * 4)
    solution = solved(areas, workers, improve_seconds=6)
    hours = hours_of(solution)
    assert sum(hours.values()) <= demand * 1.03
    part = {size: [hours[w.id] / size for w in workers if w.contracted_minutes == size * H] for size in (20, 30, 40)}
    # How evenly they are shared within each size depends on the time it had, and that on how busy the computer is.
    assert sum(part[40]) > sum(part[30]) > sum(part[20]) > 0


@pytest.mark.parametrize("minimum, maximum, start, end, level, staff", [
    (1, 3, 11, 23, NORMAL, [1, 2, 2, 2, 1, 1, 1, 1, 2, 2, 2, 1]),
    (1, 3, 11, 23, BUSY, [1, 2, 3, 3, 2, 1, 1, 2, 3, 3, 2, 1]),
    (1, 3, 11, 23, QUIET, [1] * 12),
    (2, 4, 18, 26, BUSY, [2, 3, 4, 4, 3, 2, 2, 2]),
    (0, 1, 18, 24, NORMAL, [0, 1, 1, 1, 0, 0]),
    (1, 1, 11, 23, BUSY, [1] * 12),
    (1, 2, 11, 12, BUSY, [1]),
])
def test_the_proposal_of_a_day(minimum, maximum, start, end, level, staff):
    day = 3 * DAY
    stretches = propose_day(minimum, maximum, day + start * H, day + end * H, level)
    assert [next((count for a, b, count in stretches if a <= day + hour * H < b), minimum) for hour in range(start, end)] == staff


def test_every_proposal_goes_up_and_down_little_by_little():
    for minimum in range(4):
        for maximum in range(max(1, minimum), 11):
            for start in range(6 * H, 19 * H, 30):
                for end in range(start + 4 * H, min(start + 18 * H, 30 * H), 90):
                    for level in (QUIET, NORMAL, BUSY):
                        stretches = propose_day(minimum, maximum, start, end, level)
                        staff = [minimum, *(next((count for a, b, count in stretches if a <= moment < b), minimum) for moment in range(start, end, 30)), minimum]
                        largest = -(-(maximum - minimum) // 3) or 1
                        assert max(abs(b - a) for a, b in zip(staff, staff[1:])) <= largest and minimum <= min(staff) <= max(staff) <= maximum
                        assert all(minimum <= count and start <= a < b <= end for a, b, count in stretches)
                        # Two rises at most, so one valley at most
                        turns = [b > a for a, b in zip(staff, staff[1:]) if a != b]
                        assert sum(a != b for a, b in zip(turns, turns[1:])) <= 3
