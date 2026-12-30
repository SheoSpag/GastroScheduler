"""
Weekly shift solver (OR-Tools CP-SAT). It knows nothing about the database or HTTP.

All times are minutes counted from Monday 00:00 of the week being planned, so hours
after midnight belong to the calendar day in which they really happen.

It solves in two phases:
1. Find any schedule that covers the minimum staff. If it is proven that none exists,
   the hours that stay uncovered in the best attempt are returned as the explanation.
2. With full coverage fixed, get everyone as close as possible to their contracted hours.

Shifts start and end on a one-hour grid counted from the opening time. If the week cannot
be covered that way, a half-hour grid is tried before giving up.
"""
import os
from bisect import bisect_left
from collections import defaultdict
from dataclasses import dataclass, field, replace
from functools import reduce
from itertools import accumulate
from math import ceil, floor, gcd
from random import Random
from time import monotonic

from ortools.sat.python import cp_model

from app.utils.shift_rules import MINUTES_PER_DAY, SchedulingRules, break_minutes, merge

DAYS = range(7)
SOLVED = (cp_model.OPTIMAL, cp_model.FEASIBLE)
LONG_BLOCKS = (4 * 60, 2 * 60)  # minutes
MAX_MODEL_SIZE = 2_500_000
MAX_WEEK_MODEL_SIZE = 10_000_000


@dataclass
class AreaDemand:
    id: int
    min_staff: int
    max_staff: int
    intervals: list  # (start, end) in which the area is open, without overlaps
    other_shifts: list = field(default_factory=list)  # (start, end) of its shifts from the neighbouring weeks, and of the pinned ones
    peaks: list = field(default_factory=list)  # (start, end, min_staff) that replaces the minimum meanwhile

    def needed(self, start, end):
        """The minimum in a slot, which never has a peak starting or ending inside it (see _grid)."""
        return min(self.max_staff, max((staff for s, e, staff in self.peaks if s < end and start < e), default=self.min_staff))


@dataclass
class Worker:
    id: int
    contracted_minutes: int
    area_ids: set
    blocked_days: set = field(default_factory=set)
    fixed_shifts: list = field(default_factory=list)  # (start, end) already worked elsewhere
    breaks_paid: bool = True

    def counted(self, minutes):
        """What a shift of that length takes from the contracted hours."""
        return minutes if self.breaks_paid else minutes - break_minutes(minutes)


@dataclass
class Assignment:
    worker_id: int
    area_id: int
    start: int
    end: int

    @property
    def day(self):
        return self.start // MINUTES_PER_DAY


@dataclass
class Gap:
    area_id: int
    start: int
    end: int
    missing_staff: int
    available_workers: int


@dataclass
class Solution:
    status: str  # "optimal", "feasible", "infeasible" or "timeout"
    assignments: list = field(default_factory=list)
    gaps: list = field(default_factory=list)


def solve_week(
    areas, workers, rules: SchedulingRules, cover_seconds=30.0, hours_seconds=20.0, explain_seconds=6.0
) -> Solution:
    deadline = monotonic() + cover_seconds
    covered, impossible, undecided = [], [], False

    for group_areas, group_workers in _independent_groups(areas, workers):
        # A quick relaxation detects most understaffed weeks without searching for shifts.
        known_missing = _minimum_missing(group_areas, group_workers, rules)
        status, plan, step = cp_model.INFEASIBLE, [], None
        if known_missing == 0:
            status, plan, step = _cover_everything(group_areas, group_workers, rules, deadline)
        if status in SOLVED:
            covered.append((group_areas, group_workers, rules, step, plan))
        elif status == cp_model.INFEASIBLE:
            impossible.append((group_areas, group_workers, rules, known_missing))
        else:
            undecided = True

    if impossible:
        return Solution("infeasible", gaps=[
            gap for group in impossible for gap in _explain(*group, explain_seconds / len(impossible))
        ])
    if undecided:
        return Solution("timeout")

    deadline = monotonic() + hours_seconds
    result = Solution("optimal")
    for index, group in enumerate(covered):
        # What a group does not use is left for the next ones, which are larger.
        shared = _share_hours(*group, max(0.0, deadline - monotonic()) / (len(covered) - index))
        result.assignments += shared.assignments
        if shared.status != "optimal":
            result.status = shared.status
    return result


def _independent_groups(areas, workers):
    """Areas that share no staff can be planned on their own, which is much easier. Smallest first."""
    groups = [({area.id}, [area]) for area in areas]
    for worker in workers:
        touched = [group for group in groups if group[0] & worker.area_ids]
        if len(touched) > 1:
            groups = [group for group in groups if not group[0] & worker.area_ids]
            groups.append((set().union(*(ids for ids, _ in touched)), [area for _, members in touched for area in members]))
    result = [(members, [worker for worker in workers if worker.area_ids & ids]) for ids, members in groups]
    return sorted(result, key=lambda group: len(group[0]) * len(group[1]))


def _cover_everything(areas, workers, rules, deadline):
    """
    Phase 1. Returns (solver status, assignments, grid used). No single search is good at every week:

    - A plan made in one pass is enough when there is staff to spare, however large the branch is.
    - Long blocks solve weeks with less margin.
    - Planning a few workers at a time repairs large weeks where little is missing.
    - One variable per possible shift settles tight weeks of small teams, but grows too fast.
    - _WeekModel handles everything else.

    Each grid includes the longer ones, so only the finest can prove that a week is impossible.
    """
    longest, hourly, finest = LONG_BLOCKS[0], rules.slot_minutes, rules.fine_slot_minutes

    def limit(seconds):
        return max(0.1, min(seconds, deadline - monotonic()))

    plan = _quick_plan(areas, workers, rules)
    if _missing_minutes(areas, rules, plan) == 0:
        return cp_model.FEASIBLE, plan, longest

    for step, seconds in zip(LONG_BLOCKS, (2.0, 3.0)):
        status, covered = _search_by_shifts(areas, workers, rules, step, limit(seconds))
        if status in SOLVED:
            return status, covered, step

    if status == cp_model.UNKNOWN:
        plan = _improve_by_groups(areas, workers, rules, hourly, plan, "coverage", 0, limit(3.0))
        if _missing_minutes(areas, rules, plan) == 0:
            return cp_model.FEASIBLE, plan, longest

    status, covered = _search_by_shifts(areas, workers, rules, finest, limit(8.0))
    if status != cp_model.UNKNOWN:
        return status, covered, finest

    for step in (hourly, finest):
        if _week_model_fits(areas, workers, rules, step):
            status, covered = _WeekModel(areas, workers, rules, step).fully_covered().search(limit(8.0))
            if status in SOLVED or (status == cp_model.INFEASIBLE and step == finest):
                return status, covered, step

    plan = _improve_by_groups(areas, workers, rules, finest, plan, "coverage", 0, limit(6.0))
    if _missing_minutes(areas, rules, plan) == 0:
        return cp_model.FEASIBLE, plan, finest
    return cp_model.UNKNOWN, [], finest


def _share_hours(areas, workers, rules, step, covered, seconds):
    """Phase 2. Starting from a schedule that covers everything, gets close to the contracted hours."""
    deadline = monotonic() + seconds
    grid = min(step, rules.slot_minutes)
    target = _unavoidable_cost(areas, workers, rules, grid)
    best = _add_shifts(areas, workers, rules, grid, covered, deadline)
    if _hours_cost(workers, best) == target:
        return Solution("optimal", best)

    # Normal weeks end here.
    week = _WeekModel(areas, workers, rules, grid).fully_covered() if _week_model_fits(areas, workers, rules, grid) else None
    if week:
        best, proven = week.share_hours(best, seconds * 0.15)
        if proven:
            return Solution("optimal", best)

    # Large ones get near the best result with long blocks, and then a few workers at a time.
    for blocks in LONG_BLOCKS:
        if blocks <= step and _hours_cost(workers, best) > target:
            limit = seconds * (0.125 if week else 0.2)
            status, found = _search_by_shifts(areas, workers, rules, blocks, limit, "hours", best)
            if status in SOLVED:
                best = min(best, found, key=lambda plan: _hours_cost(workers, plan))
    last_try = seconds * 0.2 if week else 0
    best = _improve_by_groups(areas, workers, rules, grid, best, "hours", target, deadline - monotonic() - last_try)
    if _hours_cost(workers, best) == target:
        return Solution("optimal", best)

    proven = False
    if week:
        best, proven = week.share_hours(best, last_try)
    return Solution("optimal" if proven else "feasible", best)


def _explain(areas, workers, rules, known_missing, seconds):
    """The uncovered hours of the best attempt at a week that is known to be impossible."""
    def missing(plan):
        return _missing_minutes(areas, rules, plan)

    best = _quick_plan(areas, workers, rules)
    for blocks in LONG_BLOCKS:
        if missing(best) > known_missing:
            status, found = _search_by_shifts(areas, workers, rules, blocks, seconds / 4, "coverage", best)
            if status in SOLVED:
                best = min(best, found, key=missing)

    finest = rules.fine_slot_minutes
    if missing(best) > known_missing:
        if _week_model_fits(areas, workers, rules, finest):
            week = _WeekModel(areas, workers, rules, finest)
            best = min(best, week.cover_the_most(best, seconds / 2, known_missing), key=missing)
        else:
            best = _improve_by_groups(areas, workers, rules, rules.slot_minutes, best, "coverage", known_missing, seconds)
    return _gaps(areas, workers, rules, best)


class _Draft:
    """A schedule built by hand, shift by shift, that never breaks a rule but may leave uncovered hours."""

    def __init__(self, areas, workers, rules, grid, plan=()):
        self.rules, self.plan = rules, []
        self.workers = {worker.id: worker for worker in workers}
        self.left = {worker.id: _budget(worker) for worker in workers}
        self.days = {worker.id: _free_days(worker, rules) for worker in workers}
        self.taken = {worker.id: list(worker.fixed_shifts) for worker in workers}
        self.blocked = {worker.id: set(worker.blocked_days) for worker in workers}
        self.openings = {area.id: _grid(area, grid) for area in areas}
        self.missing, self.room = {}, {}  # (area, slot start) -> people needed, and how many more fit
        for area in areas:
            for points in self.openings[area.id]:
                for start, end in zip(points, points[1:]):
                    fewest, most = _others_working(area.other_shifts, start, end)
                    self.missing[area.id, start] = area.needed(start, end) - fewest
                    self.room[area.id, start] = area.max_staff - most
        for item in plan:
            self.add(item, next(points for points in self.openings[item.area_id] if points[0] <= item.start < points[-1]))

    def fits(self, worker, area_id, points, start, end):
        rest = self.rules.min_rest_minutes
        return (
            self.days[worker.id] > 0
            and worker.counted(end - start) <= self.left[worker.id]
            and start // MINUTES_PER_DAY not in self.blocked[worker.id]
            and all(end + rest <= s or e + rest <= start for s, e in self.taken[worker.id])
            and all(self.room[area_id, point] > 0 for point in self._slots(points, start, end))
        )

    def add(self, item, points):
        self.plan.append(item)
        self.left[item.worker_id] -= self.workers[item.worker_id].counted(item.end - item.start)
        self.days[item.worker_id] -= 1
        self.taken[item.worker_id].append((item.start, item.end))
        self.blocked[item.worker_id].add(item.day)
        for point in self._slots(points, item.start, item.end):
            self.missing[item.area_id, point] -= 1
            self.room[item.area_id, point] -= 1

    @staticmethod
    def _slots(points, start, end):
        return points[bisect_left(points, start):bisect_left(points, end)]


def _quick_plan(areas, workers, rules):
    """
    Goes through the week once, in order. Wherever staff is missing it adds the longest shift that
    fits, for whoever has the most hours left.
    """
    draft = _Draft(areas, workers, rules, rules.slot_minutes)

    def cover(area, points, start):
        close = points[-1]
        shortest = min(rules.min_shift_minutes, close - points[0])
        ends = [end for end in points if shortest <= end - start <= rules.max_shift_minutes]
        # What remains of the opening should be long enough for another shift.
        ends.sort(key=lambda end: (end == close or close - end >= shortest, end), reverse=True)
        skilled = [worker for worker in workers if area.id in worker.area_ids]
        skilled.sort(key=lambda worker: (-draft.left[worker.id], len(worker.area_ids)))
        for end in ends:
            for worker in skilled:
                if draft.fits(worker, area.id, points, start, end):
                    draft.add(Assignment(worker.id, area.id, start, end), points)
                    return True
        return False

    slots = [(start, area, points) for area in areas for points in draft.openings[area.id] for start in points[:-1]]
    for start, area, points in sorted(slots, key=lambda slot: slot[0]):
        # Sunday's shifts cannot start after midnight: they would belong to the next week.
        while start < 7 * MINUTES_PER_DAY and draft.missing[area.id, start] > 0 and cover(area, points, start):
            pass
    return draft.plan


def _add_shifts(areas, workers, rules, grid, plan, deadline):
    """Adds shifts to a plan wherever they fit, one at a time, always for whoever has the most hours left, until the time is over."""
    draft = _Draft(areas, workers, rules, grid, plan)
    pending = {
        worker.id: [
            (area_id, points, start, end)
            for area_id in sorted(draft.openings.keys() & worker.area_ids) for points in draft.openings[area_id]
            for start, end in _possible_shifts(points, worker, rules)
        ]
        for worker in workers
    }

    def convenience(option):
        _, _, start, end = option
        remaining = draft.left[worker.id] - worker.counted(end - start)
        return remaining < grid or remaining >= rules.min_shift_minutes, end - start, -start

    while any(pending.values()) and monotonic() < deadline:
        worker = max((worker for worker in workers if pending[worker.id]), key=lambda worker: draft.left[worker.id])
        # Room and hours only shrink, so what does not fit now never will.
        options = pending[worker.id] = [option for option in pending[worker.id] if draft.fits(worker, *option)]
        if options:
            area_id, points, start, end = max(options, key=convenience)
            draft.add(Assignment(worker.id, area_id, start, end), points)
    return draft.plan


def _improve_by_groups(areas, workers, rules, grid, plan, goal, target, seconds):
    """
    Plans a few workers again while the others keep their shifts, over and over. The goal is
    "hours", for a plan that already covers everything, or "coverage".
    """
    chance = Random(1)  # noqa: S311 - only the order of the search, always the same
    deadline = monotonic() + seconds

    def cost_of(plan):
        return _hours_cost(workers, plan) if goal == "hours" else _missing_minutes(areas, rules, plan)

    def useful():
        if goal == "hours":
            worked = _worked_minutes(workers, plan)
            return [worker for worker in workers if _budget(worker) - worked[worker.id] >= grid]
        short = {area_id for area_id, *_ in uncovered(areas, rules, plan)}
        return [worker for worker in workers if worker.area_ids & short]

    cost = cost_of(plan)
    size, failures = 2, 0
    while cost > target and size <= min(4, len(workers)) and monotonic() < deadline:
        candidates = useful() or workers
        first = chance.choice(candidates)
        # In half of the attempts, only with others who can also help.
        pool = chance.choice((candidates, workers))
        nearby = [worker for worker in pool if worker is not first and worker.area_ids & first.area_ids]
        group = [first] + chance.sample(nearby, min(size - 1, len(nearby)))

        ids = {worker.id for worker in group}
        kept = [item for item in plan if item.worker_id not in ids]
        current = [item for item in plan if item.worker_id in ids]
        group_areas = [
            replace(area, other_shifts=area.other_shifts + [(item.start, item.end) for item in kept if item.area_id == area.id])
            for area in areas if any(area.id in worker.area_ids for worker in group)
        ]
        model = _WeekModel(group_areas, group, rules, grid)
        limit = min(1.5, max(0.1, deadline - monotonic()))
        if goal == "hours":
            found, _ = model.fully_covered().share_hours(current, limit)
        else:
            found = model.cover_the_most(current, limit, 0)

        found_cost = cost_of(kept + found)
        failures = 0 if found_cost < cost else failures + 1
        if found_cost <= cost:
            plan, cost = kept + found, found_cost
        if failures == 10:
            size, failures = size + 1, 0
    return plan


def uncovered(areas, rules, plan):
    """(area_id, start, end, missing staff) for every slot below the minimum."""
    for area in areas:
        changes = defaultdict(int)
        for start, end in [(item.start, item.end) for item in plan if item.area_id == area.id] + area.other_shifts:
            changes[start] += 1
            changes[end] -= 1
        segments = _grid(area, rules.fine_slot_minutes)
        moments = sorted(changes.keys() | {point for points in segments for point in points})
        staff = list(accumulate(changes.get(moment, 0) for moment in moments))
        for points in segments:
            for start, end in zip(points, points[1:]):
                missing = area.needed(start, end) - min(staff[bisect_left(moments, start):bisect_left(moments, end)])
                if missing > 0:
                    yield area.id, start, end, missing


def _missing_minutes(areas, rules, plan):
    return sum((end - start) * count for _, start, end, count in uncovered(areas, rules, plan))


def _gaps(areas, workers, rules, plan):
    grids = {area.id: _grid(area, rules.fine_slot_minutes) for area in areas}
    reachable = {  # when each worker could be in each area
        (worker.id, area_id): merge(shift for points in grids[area_id] for shift in _possible_shifts(points, worker, rules))
        for worker in workers for area_id in grids.keys() & worker.area_ids
    }
    gaps = []
    for area_id, start, end, count in uncovered(areas, rules, plan):
        available = sum(
            any(s <= start and end <= e for s, e in reachable.get((worker.id, area_id), ())) for worker in workers
        )
        last = gaps[-1] if gaps else None
        if last and (last.area_id, last.end, last.missing_staff, last.available_workers) == (area_id, start, count, available):
            last.end = end
        else:
            gaps.append(Gap(area_id, start, end, count, available))
    return gaps


def _hours_cost(workers, plan):
    """
    What phase 2 minimizes. Each quarter of the contracted hours left unassigned costs more than
    the previous one, so the missing hours are spread fairly instead of falling on one person.
    """
    worked = _worked_minutes(workers, plan)
    return sum(_cost_of(_budget(worker) - worked[worker.id], _budget(worker)) for worker in workers)


def _cost_of(shortfall, budget):
    return shortfall + sum(2 * max(0, shortfall - limit) for limit in _quarters(budget))


def _unavoidable_cost(areas, workers, rules, grid):
    """A lower bound of _hours_cost: what is left if everyone works as much as they are allowed to."""
    unit = _unit(points for area in areas for points in _grid(area, grid))
    cost = 0
    for worker in workers:
        cost += _cost_of(_budget(worker) - _most_minutes(worker, rules, unit), _budget(worker))
    return cost


def _most_minutes(worker, rules, unit):
    """The most that shifts whose length is a multiple of `unit` can add up to without exceeding the contract."""
    budget, days = _budget(worker), _free_days(worker, rules)
    if worker.breaks_paid:
        return min(budget // unit * unit, days * rules.max_shift_minutes)
    lengths = {worker.counted(minutes) for minutes in range(unit, rules.max_shift_minutes + 1, unit)}
    totals = {0}
    for _ in range(days):
        totals |= {total + length for total in totals for length in lengths if total + length <= budget}
    return max(totals)


def _quarters(budget):
    return [budget * quarter // 4 for quarter in (1, 2, 3)]


def _worked_minutes(workers, plan):
    by_id = {worker.id: worker for worker in workers}
    worked = defaultdict(int)
    for item in plan:
        worked[item.worker_id] += by_id[item.worker_id].counted(item.end - item.start)
    return worked


def _solve(model, seconds):
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = seconds
    solver.parameters.num_workers = min(8, os.cpu_count() or 1)
    solver.parameters.random_seed = 1
    return solver, solver.solve(model)


def _fixed_in_week(worker):
    return [shift for shift in worker.fixed_shifts if 0 <= shift[0] < 7 * MINUTES_PER_DAY]


def _budget(worker):
    return max(0, worker.contracted_minutes - sum(worker.counted(end - start) for start, end in _fixed_in_week(worker)))


def _free_days(worker, rules):
    return max(0, rules.max_days_per_week - len(_fixed_in_week(worker)))


def _grid(area, step):
    """Per continuous opening of the area, the times at which a shift may start or end."""
    segments = []
    for start, end in merge(area.intervals):
        points = {start, end}
        for inner_start, inner_end in area.intervals:
            if start <= inner_start < end:
                points.update(range(inner_start, inner_end, step), [inner_end])
        # Someone must be able to take over from a shift of the neighbouring weeks.
        points.update(int(moment) for shift in area.other_shifts for moment in shift if start < int(moment) < end)
        points.update(moment for peak in area.peaks for moment in peak[:2] if start < moment < end)
        segments.append(sorted(points))
    return segments


def _unit(grids):
    """The length of every shift is a multiple of this."""
    return reduce(gcd, (b - a for points in grids for a, b in zip(points, points[1:])), 0) or 1


def _others_working(shifts, start, end):
    """The fewest and the most of those shifts that are going on at once between two times."""
    moments = {start} | {moment for shift in shifts for moment in shift if start < moment < end}
    counts = [sum(s <= moment < e for s, e in shifts) for moment in moments]
    return min(counts), max(counts)


def _minimum_missing(areas, workers, rules):
    """
    A lower bound of the uncovered minutes. It only looks at how many minutes each worker can
    give to each opening, ignoring rest and exact times, so it never exceeds the real figure.
    """
    model = cp_model.CpModel()
    given = defaultdict(list)  # (worker, start day) -> minutes
    received = defaultdict(list)  # (area, interval) -> minutes
    grids = [segment for area in areas for segment in _grid(area, rules.fine_slot_minutes)]
    unit = _unit(grids)

    for worker in workers:
        longest_break = rules.max_shift_minutes - worker.counted(rules.max_shift_minutes)
        budget = _budget(worker) // unit * unit if worker.breaks_paid else _budget(worker)
        total, working = [], []
        for day in DAYS:
            if day in worker.blocked_days:
                continue
            works = model.new_bool_var("")
            working.append(works)
            earliest, latest = day * MINUTES_PER_DAY, (day + 1) * MINUTES_PER_DAY + rules.max_shift_minutes
            for area in areas:
                if area.id not in worker.area_ids:
                    continue
                for index, (start, end) in enumerate(area.intervals):
                    reachable = min(end, latest) - max(start, earliest)
                    if reachable > 0:
                        minutes = model.new_int_var(0, min(reachable, rules.max_shift_minutes), "")
                        given[worker.id, day].append(minutes)
                        received[area.id, index].append(minutes)
                        total.append(minutes)
            model.add(sum(given[worker.id, day]) <= rules.max_shift_minutes * works)
        model.add(sum(total) <= budget + longest_break * sum(working))
        model.add(sum(working) <= _free_days(worker, rules))

    missing = []
    for area in areas:
        for index, (start, end) in enumerate(area.intervals):
            helped = sum(max(0, min(end, e) - max(start, s)) for s, e in area.other_shifts)
            slots = [(a, b) for points in _grid(area, rules.fine_slot_minutes) for a, b in zip(points, points[1:]) if start <= a and b <= end]
            demand = max(0, floor(sum(area.needed(a, b) * (b - a) for a, b in slots) - helped))
            gap = model.new_int_var(0, demand, "")
            model.add(sum(received[area.id, index]) + gap >= demand)
            missing.append(gap)

    model.minimize(sum(missing))
    solver, status = _solve(model, 2.0)
    return max(0, round(solver.best_objective_bound)) if status in SOLVED else 0


def _search_by_shifts(areas, workers, rules, step, seconds, goal=None, hint=()):
    """
    One variable per possible shift. Returns (solver status, assignments). Without a goal, any
    schedule with full coverage will do; "hours" also shares out the contracted hours, and
    "coverage" allows uncovered hours and looks for the fewest.
    It does not even try if there are too many, because building the model would take too long.
    """
    model = cp_model.CpModel()
    grids = {area.id: _grid(area, step) for area in areas}
    possible = {
        (worker.id, area_id): [list(_possible_shifts(points, worker, rules)) for points in grids[area_id]]
        for worker in workers for area_id in sorted(grids.keys() & worker.area_ids)
    }
    size = 0
    for worker in workers:
        shifts = [shift for area_id in grids.keys() & worker.area_ids for segment in possible[worker.id, area_id] for shift in segment]
        size += len(shifts) * len({start for start, _ in shifts})
    if size > MAX_MODEL_SIZE:
        return cp_model.UNKNOWN, []

    hinted = {(item.worker_id, item.area_id, item.start, item.end) for item in hint}
    cost = []
    choices = []
    covering = defaultdict(list)  # (area, slot start) -> variables

    for worker in workers:
        options = []
        for area_id in sorted(grids.keys() & worker.area_ids):
            for points, shifts in zip(grids[area_id], possible[worker.id, area_id]):
                for start, end in shifts:
                    var = model.new_bool_var("")
                    options.append((var, Assignment(worker.id, area_id, start, end)))
                    for point in points[bisect_left(points, start):bisect_left(points, end)]:
                        covering[area_id, point].append(var)
        choices += options

        for day in DAYS:
            model.add_at_most_one(var for var, a in options if a.day == day)
        # At any start time, at most one shift is going on or resting.
        for moment in {a.start for _, a in options}:
            model.add_at_most_one(var for var, a in options if a.start <= moment < a.end + rules.min_rest_minutes)
        model.add(sum(var for var, _ in options) <= _free_days(worker, rules))
        minutes = sum(worker.counted(a.end - a.start) * var for var, a in options)
        model.add(minutes <= _budget(worker))
        if goal == "hours":
            shortfall = model.new_int_var(0, _budget(worker), "")
            model.add(minutes + shortfall == _budget(worker))
            terms, _ = _shortfall_cost(model, shortfall, _budget(worker))
            cost += terms

    for area in areas:
        for points in grids[area.id]:
            for start, end in zip(points, points[1:]):
                fewest, most = _others_working(area.other_shifts, start, end)
                staff = sum(covering[area.id, start])
                needed = area.needed(start, end)
                missing = model.new_int_var(0, needed if goal == "coverage" else 0, "")
                cost.append((end - start) * missing)
                model.add(staff + fewest + missing >= needed)
                model.add(staff <= max(0, area.max_staff - most))

    if goal:
        model.minimize(sum(cost))
    if hinted:
        for var, a in choices:
            model.add_hint(var, (a.worker_id, a.area_id, a.start, a.end) in hinted)
    solver, status = _solve(model, seconds)
    return status, [a for var, a in choices if solver.value(var)] if status in SOLVED else []


def _shortfall_cost(model, shortfall, budget):
    """The same as _cost_of for the solver. Returns (terms, [(variable, quarter it is counted from)])."""
    excesses = [(model.new_int_var(0, budget, ""), limit) for limit in _quarters(budget)]
    for excess, limit in excesses:
        model.add(excess >= shortfall - limit)
    return [shortfall] + [2 * excess for excess, _ in excesses], excesses


def _possible_shifts(points, worker, rules):
    """Every shift the worker could do inside a continuous opening, looking at each one on its own."""
    shortest = min(rules.min_shift_minutes, points[-1] - points[0])
    budget = _budget(worker)
    rest = rules.min_rest_minutes
    for index, start in enumerate(points):
        # Sunday's shifts cannot start after midnight: they would belong to the next week.
        if start >= 7 * MINUTES_PER_DAY or start // MINUTES_PER_DAY in worker.blocked_days:
            continue
        for end in points[index + 1:]:
            if shortest <= end - start <= rules.max_shift_minutes and worker.counted(end - start) <= budget and all(
                end + rest <= other_start or other_end + rest <= start for other_start, other_end in worker.fixed_shifts
            ):
                yield start, end


def _week_model_fits(areas, workers, rules, step):
    """Whether _WeekModel can be built in a reasonable time. Its rest rules compare each worker's slots with each other."""
    slots = {area.id: sum(len(points) - 1 for points in _grid(area, step)) for area in areas}
    return sum(sum(slots.get(area_id, 0) for area_id in worker.area_ids) ** 2 for worker in workers) <= MAX_WEEK_MODEL_SIZE


class _WeekModel:
    """
    For every worker, area and slot there are two variables: whether they are working and
    whether their shift starts there. Shifts are built from them, which is much lighter than
    having one variable per possible shift.
    """

    def __init__(self, areas, workers, rules, step):
        self.model = cp_model.CpModel()
        self.areas, self.workers, self.rules = areas, workers, rules
        self.duties = []  # (worker_id, area_id, [(start, end, working, starts)]) per continuous opening
        self.shortfalls = []  # (minutes below the contracted ones, its excesses) per worker
        self.hours_cost = []
        self.slots = []  # (area_id, start, end, missing staff variable)
        self.grids = {area.id: _grid(area, step) for area in areas}

        staff = defaultdict(list)  # (area, slot start) -> working variables
        for worker in workers:
            self._add_worker(worker, staff)

        for area in areas:
            for points in self.grids[area.id]:
                for start, end in zip(points, points[1:]):
                    needed = area.needed(start, end)
                    missing = self.model.new_int_var(0, needed, "")
                    # Shifts from the neighbouring weeks may still be going on here.
                    fewest, most = _others_working(area.other_shifts, start, end)
                    self.model.add(sum(staff[area.id, start]) + fewest + missing >= needed)
                    self.model.add(sum(staff[area.id, start]) <= max(0, area.max_staff - most))
                    self.slots.append((area.id, start, end, missing))
        self.total_missing = sum((end - start) * missing for _, start, end, missing in self.slots)

    def _add_worker(self, worker, staff):
        model, rules = self.model, self.rules
        rest, longest = rules.min_rest_minutes, rules.max_shift_minutes
        duties = []
        for area_id, segments in self.grids.items():
            if area_id in worker.area_ids:
                for points in segments:
                    slots = [(a, b, model.new_bool_var(""), model.new_bool_var("")) for a, b in zip(points, points[1:])]
                    duties.append((worker.id, area_id, slots))
        self.duties += duties
        everything = [slot for _, _, slots in duties for slot in slots]

        for _, area_id, slots in duties:
            opening_end = slots[-1][1]
            shortest = min(rules.min_shift_minutes, opening_end - slots[0][0])
            previous = None
            for start, end, working, starts in slots:
                staff[area_id, start].append(working)
                if any(start < fixed_end + rest and fixed_start < end + rest for fixed_start, fixed_end in worker.fixed_shifts):
                    model.add(working == 0)

                # A shift starts exactly where the work does.
                model.add_implication(starts, working)
                if previous is None:
                    model.add_implication(working, starts)
                else:
                    model.add_bool_or(~working, previous, starts)
                    model.add_at_most_one(previous, starts)
                previous = working

                # Sunday's shifts cannot start after midnight: they would belong to the next week.
                if start // MINUTES_PER_DAY in worker.blocked_days or start >= 7 * MINUTES_PER_DAY or start + shortest > opening_end:
                    model.add(starts == 0)
                    continue
                model.add_bool_and(
                    [w for a, _, w, _ in slots if start <= a < start + shortest]
                    # Too late for this shift and, because of the rest, too early for another one.
                    + [~w for a, b, w, _ in slots if b > start + longest and start <= a < start + shortest + rest]
                    # Nobody works in the hours before a shift, nor in two areas at once.
                    + [~w for a, b, w, _ in everything if w is not working and a < start < b + rest]
                ).only_enforce_if(starts)

        # Also implied by the rest: how many shifts fit in the contracted hours.
        lengths = [min(rules.min_shift_minutes, slots[-1][1] - slots[0][0]) for *_, slots in duties]
        if lengths:
            least = min(lengths) - (longest - worker.counted(longest))
            model.add(sum(starts for *_, starts in everything) <= _budget(worker) // max(1, least))

        by_day = defaultdict(list)
        for start, _, _, starts in everything:
            by_day[start // MINUTES_PER_DAY].append(starts)
        for starts in by_day.values():
            model.add_at_most_one(starts)
        model.add(sum(starts for *_, starts in everything) <= _free_days(worker, rules))

        budget = _budget(worker)
        shortfall = model.new_int_var(0, budget, "")
        unpaid = [] if worker.breaks_paid else [term for _, _, slots in duties for term in self._unpaid_breaks(slots)]
        model.add(sum((end - start) * working for start, end, working, _ in everything) - sum(unpaid) + shortfall == budget)
        terms, excesses = _shortfall_cost(model, shortfall, budget)
        self.hours_cost += terms
        self.shortfalls.append((shortfall, excesses))

    def _unpaid_breaks(self, slots):
        """The breaks of the shifts of an opening: minutes that depend on how long each one is."""
        taken = 0
        for length in range(1, self.rules.max_shift_minutes + 1):
            added = break_minutes(length) - taken
            if not added:
                continue
            taken += added
            for start, _, _, starts in slots:
                # It is at least that long if they still work in the slot of that minute.
                still = next((working for a, b, working, _ in slots if a < start + length <= b), None)
                if still is not None:
                    has_break = self.model.new_bool_var("")
                    self.model.add_implication(has_break, starts)
                    self.model.add_implication(has_break, still)
                    self.model.add_bool_or(~starts, ~still, has_break)
                    yield added * has_break

    def search(self, seconds):
        """Returns (solver status, assignments): infeasible means proven impossible on this grid."""
        solver, status = _solve(self.model, seconds)
        return status, self._chosen(solver) if status in SOLVED else []

    def fully_covered(self):
        """Requires the minimum staff at every moment."""
        for *_, missing in self.slots:
            self.model.add(missing == 0)

        # Nobody can be there at two moments that are a full shift apart, so an opening needs a
        # new team for each of them. It follows from the other rules, but stating it lets the
        # solver discard understaffed weeks by counting shifts instead of trying them.
        starts = defaultdict(list)
        for _, area_id, slots in self.duties:
            starts[area_id, slots[0][0]] += [start for *_, start in slots]
        for area in self.areas:
            for points in self.grids[area.id]:
                if not any(start < points[-1] and points[0] < end for start, end in area.other_shifts):
                    teams = ceil((points[-1] - points[0]) / self.rules.max_shift_minutes)
                    fewest = min(area.needed(start, end) for start, end in zip(points, points[1:]))
                    self.model.add(sum(starts[area.id, points[0]]) >= teams * fewest)
        return self

    def cover_the_most(self, plan, seconds, known_missing):
        """Only to explain an impossible week. Returns the plan found, or the same one."""
        self.model.add(self.total_missing >= known_missing)
        self.model.minimize(self.total_missing)
        self._start_from(plan)
        status, found = self.search(seconds)
        return found if status in SOLVED else plan

    def share_hours(self, plan, seconds):
        """Improves a plan that covers everything. Returns (plan, whether it is proven to be the best)."""
        self.model.minimize(sum(self.hours_cost))
        self._start_from(plan)
        status, found = self.search(seconds)
        best = min(plan, found, key=lambda p: _hours_cost(self.workers, p)) if status in SOLVED else plan
        return best, status == cp_model.OPTIMAL

    def _start_from(self, plan):
        self.model.clear_hints()
        by_place = defaultdict(list)
        for item in plan:
            by_place[item.worker_id, item.area_id].append(item)
        for worker_id, area_id, slots in self.duties:
            shifts = by_place[worker_id, area_id]
            for start, _, working, starts in slots:
                self.model.add_hint(working, any(item.start <= start < item.end for item in shifts))
                self.model.add_hint(starts, any(item.start == start for item in shifts))

        worked = _worked_minutes(self.workers, plan)
        for worker, (shortfall, excesses) in zip(self.workers, self.shortfalls):
            below = _budget(worker) - worked[worker.id]
            self.model.add_hint(shortfall, below)
            for excess, limit in excesses:
                self.model.add_hint(excess, max(0, below - limit))

    def _chosen(self, solver):
        chosen = []
        for worker_id, area_id, slots in self.duties:
            for start, end, working, starts in slots:
                if solver.value(starts):
                    chosen.append(Assignment(worker_id, area_id, start, end))
                elif solver.value(working):
                    chosen[-1].end = end
        return chosen
