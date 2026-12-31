"""Tests of the solver on its own, without a database or HTTP."""
from collections import defaultdict
from time import monotonic, perf_counter

from app.utils.shift_rules import MINUTES_PER_DAY as DAY, RULES
from services.scheduler import AreaDemand, Assignment, Worker, _Bounds, _repair, _share_better
from services.scheduler import solve_week as solve_week_with

H = 60


def solve_week(areas, workers, **times):
    return solve_week_with(areas, workers, RULES, **times)


def area(id=1, min_staff=1, max_staff=2, window=(10 * H, 18 * H), days=range(7)):
    return AreaDemand(id, min_staff, max_staff, [(day * DAY + window[0], day * DAY + window[1]) for day in days])


def worker(id, hours=40, areas=(1,), **kwargs):
    return Worker(id, round(hours * H), set(areas), **kwargs)


def assert_valid(solution, areas, workers):
    """Checks every rule independently from how the solver models them."""
    by_worker = defaultdict(list)
    for item in solution.assignments:
        by_worker[item.worker_id].append(item)

    for w in workers:
        shifts = sorted(by_worker[w.id], key=lambda s: s.start)
        assert len({s.day for s in shifts}) == len(shifts) <= RULES.max_days_per_week
        assert not {s.day for s in shifts} & w.blocked_days
        assert {s.area_id for s in shifts} <= w.area_ids
        lengths = [s.end - s.start for s in shifts]
        unpaid = 0 if w.breaks_paid else sum(45 if length > 9 * H else 30 if length > 6 * H else 0 for length in lengths)
        assert sum(lengths) - unpaid <= w.contracted_minutes
        intervals = sorted([(s.start, s.end) for s in shifts] + w.fixed_shifts)
        for (_, end), (start, _) in zip(intervals, intervals[1:]):
            assert start - end >= RULES.min_rest_minutes
        for s in shifts:
            assert RULES.min_shift_minutes <= s.end - s.start <= RULES.max_shift_minutes

    for a in areas:
        for minute in range(0, 9 * DAY, 15):
            staff = sum(s.area_id == a.id and s.start <= minute < s.end for s in solution.assignments)
            if any(start <= minute < end for start, end in a.intervals):
                assert a.min_staff <= staff <= a.max_staff
            else:
                assert staff == 0


def test_schedule_meets_every_rule():
    areas = [area(1, window=(9 * H, 23 * H)), area(2, max_staff=1, window=(11 * H + 30, 20 * H))]
    workers = [
        worker(1, areas=(1, 2)), worker(2, areas=(1,), blocked_days={0, 1}), worker(3, areas=(1,)),
        worker(4, areas=(2,)), worker(5, areas=(1, 2)), worker(6, areas=(2,)),
    ]
    solution = solve_week(areas, workers)

    assert solution.status in ("optimal", "feasible")
    assert_valid(solution, areas, workers)


def test_overnight_area():
    areas = [area(window=(18 * H, 26 * H))]
    workers = [worker(1), worker(2)]
    solution = solve_week(areas, workers)

    assert solution.status in ("optimal", "feasible")
    assert_valid(solution, areas, workers)


def test_the_hours_are_shared():
    areas = [area(max_staff=2, days=range(5))]
    solution = solve_week(areas, [worker(1, hours=20), worker(2, hours=20)])

    hours = defaultdict(int)
    for item in solution.assignments:
        hours[item.worker_id] += (item.end - item.start) / H
    assert solution.status == "optimal"
    assert hours == {1: 20, 2: 20}


def test_unpaid_breaks_do_not_use_contracted_hours():
    """Five shifts of eight hours are 37.5 hours of work: with 37.5 hours of contract they only fit if breaks are not paid."""
    areas = [area(max_staff=1, days=range(5))]
    paid, unpaid = worker(1, hours=37.5), worker(1, hours=37.5, breaks_paid=False)
    assert solve_week(areas, [paid]).status == "infeasible"
    solution = solve_week(areas, [unpaid])
    assert solution.status == "optimal"
    assert [item.end - item.start for item in solution.assignments] == [8 * H] * 5
    # Fewer hours are really not enough
    assert solve_week(areas, [worker(1, hours=37, breaks_paid=False)]).status == "infeasible"


def test_a_team_with_unpaid_breaks():
    areas = [area(1, window=(9 * H, 23 * H)), area(2, max_staff=1, window=(11 * H + 30, 20 * H))]
    workers = [worker(number, hours=hours, areas=(1, 2), breaks_paid=False) for number, hours in enumerate((38, 38, 30, 30, 20, 20), 1)]
    solution = solve_week(areas, workers)
    assert solution.status in ("optimal", "feasible")
    assert_valid(solution, areas, workers)


def test_a_large_branch_with_unpaid_breaks():
    areas = [area(number, 2, 5, window=(10 * H, 24 * H)) for number in (1, 2, 3)]
    workers = [worker(number, hours=38, areas=(number % 3 + 1,), breaks_paid=False) for number in range(1, 31)]
    start = perf_counter()
    solution = solve_week(areas, workers)
    assert solution.status in ("optimal", "feasible") and perf_counter() - start < 60
    assert_valid(solution, areas, workers)


def test_infeasible_explains_the_exact_gap():
    # The only worker has Wednesday blocked and nobody else can cover it.
    solution = solve_week([area(days=[1, 2])], [worker(1, blocked_days={2})])

    assert solution.status == "infeasible"
    assert not solution.assignments
    assert len(solution.gaps) == 1
    gap = solution.gaps[0]
    assert (gap.start, gap.end) == (2 * DAY + 10 * H, 2 * DAY + 18 * H)
    assert (gap.missing_staff, gap.available_workers) == (1, 0)


def test_rest_applies_to_shifts_from_the_previous_week():
    # Finished on Monday at 02:00, so Monday at 10:00 is too early.
    tired = worker(1, fixed_shifts=[(-4 * H, 2 * H)])
    assert solve_week([area(days=[0])], [tired]).status == "infeasible"
    assert solve_week([area(days=[1])], [tired]).status == "optimal"


def test_no_workers():
    solution = solve_week([area(days=[0])], [])
    assert solution.status == "infeasible"


def test_shifts_after_midnight_belong_to_the_next_day():
    # Open from Monday 18:00 to Tuesday 06:00, and nobody can start a shift on Tuesday.
    night = [area(max_staff=1, window=(18 * H, 30 * H), days=[0])]
    blocked = [worker(1, hours=8, blocked_days={1}), worker(2, hours=8, blocked_days={1})]
    solution = solve_week(night, blocked)
    assert_valid(solution, night, blocked)
    assert solution.status in ("optimal", "feasible")
    assert {s.day for s in solution.assignments} == {0}


def test_area_open_until_dawn_every_day():
    areas = [area(window=(18 * H, 30 * H))]
    workers = [worker(number) for number in range(1, 6)]
    solution = solve_week(areas, workers)
    assert solution.status in ("optimal", "feasible")
    assert_valid(solution, areas, workers)


def test_shifts_can_cross_midnight_when_open_around_the_clock():
    # Two adjoining openings: worker 2 cannot start on Tuesday, but a Monday shift may run past midnight.
    areas = [AreaDemand(1, 1, 1, [(16 * H, 24 * H), (24 * H, 32 * H)])]
    workers = [worker(1, hours=8), worker(2, hours=8, blocked_days={1})]
    solution = solve_week(areas, workers)
    assert solution.status in ("optimal", "feasible")
    assert_valid(solution, areas, workers)


def test_half_hour_shifts_are_tried_before_giving_up():
    areas = [area(max_staff=1, window=(10 * H, 22 * H), days=[0])]
    workers = [Worker(1, 401, {1}), Worker(2, 332, {1})]  # 6.7 and 5.5 hours
    solution = solve_week(areas, workers)
    assert solution.status == "optimal"
    assert_valid(solution, areas, workers)


def test_not_enough_contracted_hours_is_explained_quickly():
    # 56 hours to cover with 55.4 contracted ones.
    start = perf_counter()
    solution = solve_week([area()], [Worker(1, 1661, {1}), Worker(2, 1661, {1})])
    assert solution.status == "infeasible"
    assert sum(gap.missing_staff * (gap.end - gap.start) for gap in solution.gaps) == 60
    assert perf_counter() - start < 11


def test_tight_week_open_around_the_clock():
    areas = [AreaDemand(1, 2, 3, [(day * DAY, (day + 1) * DAY) for day in range(7)])]
    workers = [Worker(number, 2215, {1}) for number in range(10)]
    solution = solve_week(areas, workers)
    assert solution.status in ("optimal", "feasible")
    assert_valid(solution, areas, workers)


def test_new_shift_as_soon_as_the_rest_ends():
    # The only worker does Monday 10:00-14:00 and may start again on Tuesday at 01:00.
    areas = [AreaDemand(1, 1, 1, [(10 * H, 14 * H), (25 * H, 29 * H)])]
    solution = solve_week(areas, [worker(1, hours=8)])
    assert solution.status == "optimal"
    # The same with a single continuous opening and a colleague in between.
    areas = [AreaDemand(1, 1, 1, [(10 * H, 33 * H)])]
    workers = [worker(1, hours=12), worker(2, hours=8, blocked_days={1}), worker(3, hours=4, blocked_days={1})]
    solution = solve_week(areas, workers)
    assert solution.status == "optimal"
    assert_valid(solution, areas, workers)


def test_shifts_from_the_previous_week_count_as_staff():
    areas = [AreaDemand(1, 1, 1, [(0, 8 * H)], other_shifts=[(-4 * H, 4 * H)])]
    solution = solve_week(areas, [worker(1)])
    assert [(s.start, s.end) for s in solution.assignments] == [(4 * H, 8 * H)]


def test_impossible_week_is_explained_even_if_the_hours_would_suffice():
    areas = [
        AreaDemand(1, 1, 2, [(day * DAY + 14 * H, day * DAY + 25 * H) for day in range(7)]),
        AreaDemand(2, 1, 1, [(day * DAY + 10 * H, day * DAY + 17 * H + 15) for day in range(7)]),
    ]
    workers = [Worker(1, 1661, {1}), Worker(2, 830, {2}), Worker(3, 1938, {1, 2}), Worker(4, 1661, {2}), Worker(5, 1938, {1, 2})]
    solution = solve_week(areas, workers)
    assert solution.status == "infeasible"
    assert solution.gaps


def test_previous_shifts_that_hand_over_inside_a_slot():
    # Someone is always there until 08:00, so nobody else is needed nor allowed before.
    areas = [AreaDemand(1, 1, 1, [(0, 12 * H)], other_shifts=[(-H, 2 * H + 15), (2 * H + 15, 8 * H)])]
    solution = solve_week(areas, [worker(1)])
    assert [(s.start, s.end) for s in solution.assignments] == [(8 * H, 12 * H)]


def test_previous_shift_that_ends_seconds_early_leaves_a_gap_to_cover():
    areas = [AreaDemand(1, 1, 2, [(0, 8 * H)], other_shifts=[(-H, 4 * H - 0.5)])]
    solution = solve_week(areas, [worker(1)])
    assert solution.assignments[0].start < 4 * H - 0.5


def test_impossible_week_is_detected_by_counting_shifts():
    # 11.5 hours need two teams of two every night, 28 shifts, and these workers can do 27.
    areas = [AreaDemand(1, 2, 3, [(day * DAY + 16 * H, day * DAY + 27 * H + 30) for day in range(7)])]
    workers = [Worker(i, hours * 60 * 12 // 52, {1}) for i, hours in enumerate([173, 30, 30, 173, 120, 173, 30])]
    assert solve_week(areas, workers).status == "infeasible"


def test_take_over_from_a_previous_shift_outside_the_grid():
    areas = [AreaDemand(1, 1, 1, [(0, 8 * H)], other_shifts=[(-4 * H, 3 * H + 15)])]
    solution = solve_week(areas, [worker(1)])
    assert [(s.start, s.end) for s in solution.assignments] == [(3 * H + 15, 8 * H)]


def test_impossible_dinner_service_with_a_small_team():
    # Four blocks of four hours a day are 28 a week, and the contracts allow 27.
    areas = [area(min_staff=2, max_staff=3, window=(15 * H + 30, 23 * H + 30))]
    workers = [Worker(i, hours * 60 * 12 // 52, {1}) for i, hours in enumerate([80, 173, 30, 173, 80])]
    assert solve_week(areas, workers).status == "infeasible"


def test_large_branch_open_around_the_clock():
    areas = [area(id=i, max_staff=3, window=(0, 24 * H)) for i in (1, 2, 3)]
    workers = [worker(i, hours=36, areas=(i % 3 + 1, (i + 1) % 3 + 1)) for i in range(20)]
    solution = solve_week(areas, workers, improve_seconds=2)
    assert_valid(solution, areas, workers)


def test_two_areas_around_the_clock_sharing_the_whole_team():
    areas = [area(id=i, max_staff=3, window=(0, 24 * H)) for i in (1, 2)]
    workers = [worker(i, hours=36, areas=(1, 2)) for i in range(14)]
    solution = solve_week(areas, workers, improve_seconds=2)
    assert_valid(solution, areas, workers)


def test_a_large_branch_only_works_the_hours_it_needs():
    areas = [area(id=i, max_staff=3, window=(0, 24 * H)) for i in range(5)]
    workers = [worker(i, hours=36, areas=(i % 5, (i + 1) % 5)) for i in range(40)]
    solution = solve_week(areas, workers)
    assert_valid(solution, areas, workers)
    # Whether it had time to prove that it is the best one depends on how busy the computer is.
    assert sum(s.end - s.start for s in solution.assignments) == 5 * 168 * H


def test_impossible_large_week_is_always_explained():
    # Only one person can work in the last area, which opens 112 hours: 76 stay uncovered.
    areas = [area(id=i, max_staff=3, window=(10 * H, 26 * H)) for i in (1, 2, 3)]
    workers = [worker(i, hours=36, areas=(1, 2)) for i in range(19)] + [worker(19, hours=36, areas=(3,))]
    solution = solve_week(areas, workers)
    assert solution.status == "infeasible"
    assert {gap.area_id for gap in solution.gaps} == {3}
    assert sum(gap.missing_staff * (gap.end - gap.start) for gap in solution.gaps) == 76 * H


def test_impossible_week_is_explained_without_time_to_search():
    solution = solve_week([area(min_staff=2)], [worker(1)], explain_seconds=0)
    assert solution.status == "infeasible" and solution.gaps


def test_large_branch_where_everyone_can_work_everywhere():
    areas = [area(id=i, max_staff=3, window=(0, 24 * H)) for i in range(4)]
    workers = [worker(i, hours=36, areas=range(4)) for i in range(40)]
    solution = solve_week(areas, workers)
    assert_valid(solution, areas, workers)
    assert sum(s.end - s.start for s in solution.assignments) == 4 * 168 * H


def test_gaps_of_a_large_week_are_only_the_real_ones():
    areas = [area(id=i, max_staff=3, window=(0, 24 * H)) for i in range(5)]
    workers = [worker(i, hours=36, areas=range(4)) for i in range(39)] + [worker(39, hours=36, areas=(4,))]
    solution = solve_week(areas, workers)
    assert solution.status == "infeasible"
    assert {gap.area_id for gap in solution.gaps} == {4}
    assert sum(gap.missing_staff * (gap.end - gap.start) for gap in solution.gaps) == 132 * H


def test_a_large_week_that_needs_half_hours_is_not_called_impossible():
    # The last area can only be covered with half-hour times, and shares no staff with the others.
    areas = [area(id=i, max_staff=3, window=(10 * H, 26 * H)) for i in (1, 2, 3)]
    areas.append(area(id=4, window=(11 * H + 30, 24 * H + 30)))
    workers = [worker(i, hours=36, areas=(1, 2, 3)) for i in range(25)]
    workers += [Worker(25 + i, hours * 60 * 12 // 52, {4}) for i, hours in enumerate((160, 80, 160))]
    solution = solve_week(areas, workers)
    assert_valid(solution, areas, workers)


def test_only_the_finest_grid_proves_a_week_impossible(monkeypatch):
    # Same as the half-hour test, but without room for the half-hour models.
    monkeypatch.setattr("services.scheduler._week_model_fits", lambda areas, workers, rules, step: step >= 60)
    monkeypatch.setattr("services.scheduler.MAX_MODEL_SIZE", 0)
    monkeypatch.setattr("services.scheduler._cover_by_groups", lambda areas, workers, rules, grid, plan, *_: plan)
    areas = [area(id=1, window=(10 * H, 19 * H))]
    workers = [Worker(i, 20 * 60 * 12 // 52, {1}) for i in range(14)]
    assert solve_week(areas, workers).status == "timeout"

def test_a_repair_takes_whoever_manages_out_of_their_role():
    """What has to be covered comes first, although leaving a gap of management costs a lot too."""
    bar, management = area(1, days=range(5)), area(2, max_staff=1, days=range(5))
    management.gives_way = True
    workers = [worker(1, blocked_days={0}), worker(2, areas=(1, 2), avoided_areas={1})]
    at = lambda person, place, day: Assignment(person, place, day * DAY + 10 * H, day * DAY + 18 * H)
    plan = [*(at(1, 1, day) for day in range(1, 5)), *(at(2, 2, day) for day in range(5))]
    repaired = _repair([bar, management], workers, RULES, plan, 2)
    assert repaired and {item.area_id for item in repaired if item.start < DAY} == {1}

def test_sharing_better_stops_with_the_time_to_improve():
    team = [worker(day, preferred_days={day}) for day in range(5)]
    plan = [Assignment((day + 1) % 5, 1, day * DAY + 10 * H, day * DAY + 18 * H) for day in range(5)]  # each one has the day of another
    share = lambda seconds: _share_better([area(days=range(5))], team, RULES, RULES.slot_minutes, plan, _Bounds(40 * H, 0), monotonic() + seconds)
    assert share(0) is plan
    assert {(item.worker_id, item.start // DAY) for item in share(5)} == {(day, day) for day in range(5)}
