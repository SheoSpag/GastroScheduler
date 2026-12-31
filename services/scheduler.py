"""
Weekly shift solver (OR-Tools CP-SAT). It knows nothing about the database or HTTP.

All times are minutes counted from Monday 00:00 of the week being planned, so hours
after midnight belong to the calendar day in which they really happen.

The demand is the minimum staff of each area at each hour, and is always covered. What it
looks for, in this order (the weights are in _Weights):

1. People of management leave their role only if the demand needs them.
2. The minimum of management, which may stay uncovered (AreaDemand.gives_way).
3. The fewest hours. Contracts are a maximum: nobody gets a shift only to complete theirs.
4. Those hours go first to the largest contracts, and are shared out among equal ones.
5. The role, and then the days and the part of the day, that each person prefers.
6. A staff that goes up and down with the demand, without bumps where shifts overlap.

It works in two steps, because deciding everything at once only suits small teams:

- Which shifts are needed, without names (_needed_shifts), and who does each one (_best_plan).
- If nobody can do exactly those, any schedule that covers the demand (_cover_everything).
  When it is proven that none exists, the hours that stay uncovered in the best attempt are
  returned as the explanation.

Then a few people at a time are planned again to improve the result.

Shifts start and end on a one-hour grid counted from the opening time. If the week cannot
be covered that way, a half-hour grid is tried before giving up.
"""
import os
from bisect import bisect_left
from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace
from functools import reduce
from itertools import accumulate
from math import ceil, floor, gcd
from random import Random
from threading import Event, Thread
from time import monotonic

from ortools.sat.python import cp_model

from app.utils.shift_rules import MINUTES_PER_DAY, SchedulingRules, break_minutes, merge
from services.exchanges import Exchanges, neighbours

DAYS = range(7)
SOLVED = (cp_model.OPTIMAL, cp_model.FEASIBLE)
LONG_BLOCKS = (4 * 60, 2 * 60)  # minutes
MAX_MODEL_SIZE = 2_500_000
MAX_WEEK_MODEL_SIZE = 10_000_000
MAX_WHOLE_TEAM = 9_000  # possible shifts up to which everything is decided at once
SMALL_TEAM = 2_500  # and up to which that is quick
WORTH_SHARING = 2_000  # cost of the preferences that are not met from which it is worth deciding again who does each shift
DAWN, AFTERNOON = 5 * 60, 15 * 60  # shifts that start in between are of the morning, and the rest of the evening


class _Weights:
    """Cost of each minute. Each one outweighs what the following ones can save, except the last, which counts people."""
    AWAY = 5_000_000  # somebody of management in another role
    MISSING = 400_000  # of a minimum that gives way: a shift is up to ten times longer than the gap it closes
    WORKED = 25_000
    UNFAIR = 5_000  # somebody with a larger contract gets a smaller part of it
    SHORTFALL = 4  # per hour of contract, and more the further they are from it: see _shortfall_steps
    ROLE = 12
    WHEN = 1  # another day or another part of the day
    BUMP = 20
    SHIFT = 15


@dataclass
class AreaDemand:
    id: int
    min_staff: int
    max_staff: int
    intervals: list  # (start, end) in which the area is open, without overlaps
    other_shifts: list = field(default_factory=list)  # (start, end) of its shifts from the neighbouring weeks, and of the pinned ones
    peaks: list = field(default_factory=list)  # (start, end, min_staff) that replaces the minimum meanwhile
    gives_way: bool = False  # its minimum may stay uncovered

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
    avoided_areas: set = field(default_factory=set)  # only if the demand of the others needs it
    preferred_areas: set = field(default_factory=set)
    preferred_days: set = field(default_factory=set)
    preferred_band: str | None = None  # "morning" or "evening"

    def counted(self, minutes):
        """What a shift of that length takes from the contracted hours."""
        return minutes if self.breaks_paid else minutes - break_minutes(minutes)

    def dislikes(self, area_id, start):
        """The cost of each minute of a shift there, because of where and when it is."""
        band = "morning" if DAWN <= start % MINUTES_PER_DAY < AFTERNOON else "evening"
        return (
            _Weights.AWAY * (area_id in self.avoided_areas)
            + _Weights.ROLE * (bool(self.preferred_areas) and area_id not in self.preferred_areas)
            + _Weights.WHEN * (bool(self.preferred_days) and start // MINUTES_PER_DAY not in self.preferred_days)
            + _Weights.WHEN * (self.preferred_band not in (None, band))
        )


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
    areas, workers, rules: SchedulingRules, cover_seconds=30.0, improve_seconds=8.0, explain_seconds=6.0
) -> Solution:
    deadline = monotonic() + cover_seconds
    covered, impossible, undecided = [], [], False

    for group_areas, group_workers in _independent_groups(areas, workers):
        demand = [area for area in group_areas if not area.gives_way]
        # A quick relaxation detects most understaffed weeks without searching for shifts.
        known_missing = _minimum_missing(demand, group_workers, rules)
        status, plan, step, bounds = cp_model.INFEASIBLE, [], rules.slot_minutes, None
        if known_missing == 0 and not group_workers:
            continue  # nobody is needed, and there is nobody
        if known_missing == 0:
            status, plan, bounds = _with_the_needed_shifts(group_areas, group_workers, rules, deadline)
            if status not in SOLVED:
                status, plan, step = _cover_everything(demand, group_workers, rules, deadline)
                plan = _without_the_unneeded(demand, rules, plan)
        if status in SOLVED:
            covered.append((group_areas, group_workers, rules, min(step, rules.slot_minutes), plan, bounds))
        elif status == cp_model.INFEASIBLE:
            impossible.append((demand, group_workers, rules, known_missing))
        else:
            undecided = True

    if impossible:
        return Solution("infeasible", gaps=[
            gap for group in impossible for gap in _explain(*group, explain_seconds / len(impossible))
        ])
    if undecided:
        return Solution("timeout")

    deadline = monotonic() + improve_seconds
    result = Solution("optimal")
    for index, group in enumerate(covered):
        # What a group does not use is left for the next ones, which are larger.
        fair = max(0.0, deadline - monotonic()) / (len(covered) - index)
        # A small team does not need all the time either. It stops much sooner once nothing gets better.
        plan, proven = _improve(*group, min(2 + len(group[1]) / 4, fair * 0.75), monotonic() + fair)
        result.assignments += plan
        if not proven:
            result.status = "feasible"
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
        plan = _cover_by_groups(areas, workers, rules, hourly, plan, limit(3.0))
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

    plan = _cover_by_groups(areas, workers, rules, finest, plan, limit(6.0))
    if _missing_minutes(areas, rules, plan) == 0:
        return cp_model.FEASIBLE, plan, finest
    return cp_model.UNKNOWN, [], finest


@dataclass
class _Bounds:
    """What no plan of these people can improve."""
    hours: float  # minutes, in fact
    cost: float  # of everything but how the hours are shared out

    def reached_by(self, areas, workers, rules, plan):
        """Whether it has no hour too many, nobody of management where they are not needed, nor a gap that could be closed."""
        return _cost(areas, workers, rules, plan, shared=False) - self.cost < _Weights.WORKED * rules.slot_minutes


def _with_the_needed_shifts(areas, workers, rules, deadline):
    """Returns (status, plan, _Bounds). Being unable to do it this way does not prove anything about the week."""
    def limit(seconds):
        return max(0.1, min(seconds, (deadline - monotonic()) / 4))

    bounds, tried, best = None, [], None
    for by_areas in (False, True):  # the second one knows more about the team, but takes much longer in a large one
        shapes, found = _needed_shifts(areas, workers, rules, limit(5.0), by_areas)
        if shapes is None:
            continue
        bounds = found if bounds is None else _Bounds(max(bounds.hours, found.hours), max(bounds.cost, found.cost))
        if shapes in tried:
            continue
        tried.append(shapes)
        plan, complete = _hand_out(areas, workers, rules, shapes)
        if not complete:
            status, found = _best_plan(areas, workers, rules, rules.slot_minutes, limit(1.0), shapes=shapes, wishes=False)
            plan = found if status in SOLVED else _repair(areas, workers, rules, plan, limit(2.0))
            if plan is None:
                continue
        plan = _exchange(areas, workers, rules, rules.slot_minutes, plan, bounds)
        if best is None or _cost(areas, workers, rules, plan) < _cost(areas, workers, rules, best):
            best = plan
        if bounds.reached_by(areas, workers, rules, best):
            break
    return (cp_model.UNKNOWN, [], bounds) if best is None else (cp_model.FEASIBLE, best, bounds)


def _hand_out(areas, workers, rules, shapes):
    """Somebody for each of those shifts. Returns (plan, whether it found who for all of them)."""
    shifts = [shape for shape, count in shapes.items() for _ in range(count)]
    search = Exchanges(_Costs(areas, workers, rules, rules.slot_minutes, [Assignment(None, *shift) for shift in shifts]), workers, rules)
    missing = search.hand_out(shifts, monotonic() + 0.3)
    return _plan_of(search, workers), not missing


def _repair(areas, workers, rules, plan, seconds):
    """
    Closes the gaps of a plan by changing the shifts of a few people at a time, or returns None. If it cannot, it
    tries again as if there were no management: leaving a gap costs less than taking one of them out of their role.
    """
    demand = [area for area in areas if not area.gives_way]
    lenient = [replace(area, gives_way=True) for area in areas]
    only_demand = [replace(area, min_staff=0, peaks=[], gives_way=True) if area.gives_way else replace(area, gives_way=True) for area in areas]
    helpful = [replace(worker, avoided_areas=set()) for worker in workers]
    for wanted, team in ((lenient, workers), (only_demand, helpful))[:2 if len(demand) < len(areas) else 1]:
        found = _improve_by_groups(wanted, team, rules, rules.slot_minutes, plan, seconds, lambda found: not _missing_minutes(demand, rules, found))
        if not _missing_minutes(demand, rules, found):
            return found
    return None


def _exchange(areas, workers, rules, step, plan, bounds=None, seconds=None):
    """The same plan, made better by exchanging shifts."""
    place = {worker.id: index for index, worker in enumerate(workers)}
    search = Exchanges(_Costs(areas, workers, rules, step, plan), workers, rules)
    search.start([(place[item.worker_id], (item.area_id, item.start, item.end)) for item in plan])
    # Its cost does not count the staff, so what it can save at most is a difference.
    enough = None
    if bounds:
        enough = search.cost - (_cost(areas, workers, rules, plan) - bounds.cost - _least_unshared(workers, bounds.hours))
    search.improve(monotonic() + (0.2 + len(workers) / 100 if seconds is None else seconds), enough)
    return _plan_of(search, workers)


def _plan_of(search, workers):
    return [Assignment(worker.id, *shift) for worker, shifts in zip(workers, search.at) for shift in shifts.values()]


def _least_unshared(workers, minutes):
    """What it costs at least that those minutes do not complete every contract: they go where they save the most."""
    cost, steps = 0, []
    for worker in workers:
        budget, limits = _budget(worker), _shortfall_steps(worker)
        cost += _Costs.shortfall(worker, budget)
        ends = [limit for limit, _ in limits[1:]] + [budget]
        weight = 0
        for (limit, more), end in zip(limits, ends):
            weight += more
            if min(end, budget) > limit:
                steps.append((weight, min(end, budget) - limit))
    for weight, length in sorted(steps, reverse=True):
        used = min(length, minutes)
        cost, minutes = cost - weight * used, minutes - used
    return cost


def _needed_shifts(areas, workers, rules, seconds, by_areas):
    """
    The shifts that cover the demand in the fewest hours, without deciding who does them. People are
    counted together: how many there are each day, resting included, and the hours they add up to. It
    counts apart those of management and, with `by_areas`, those who know each combination of areas.
    Returns ({(area, start, end): how many}, _Bounds) or (None, None).
    """
    model = cp_model.CpModel()
    teams = defaultdict(list)
    for worker in workers:
        if _budget(worker) and _free_days(worker, rules):
            teams[bool(worker.avoided_areas), by_areas and frozenset(worker.area_ids), by_areas and frozenset(worker.avoided_areas)].append(worker)

    grids = {area.id: _grid(area, rules.slot_minutes) for area in areas}
    unit = _unit(points for segments in grids.values() for points in segments)

    def limit(options, team):
        """What those people can do at most, all together."""
        for day in DAYS:
            model.add(sum(var for var, _, start, _ in options if start // MINUTES_PER_DAY == day) <= sum(day not in worker.blocked_days for worker in team))
        for moment in {start for _, _, start, _ in options}:
            model.add(sum(var for var, _, start, end in options if start <= moment < end + rules.min_rest_minutes) <= len(team))
        model.add(sum(var for var, *_ in options) <= sum(min(_free_days(worker, rules), 7 - len(worker.blocked_days)) for worker in team))
        budget = sum(_budget(worker) // unit * unit if worker.breaks_paid else _budget(worker) for worker in team)
        model.add(sum(team[0].counted(end - start) * var for var, _, start, end in options) <= budget)

    counts, covering, worked, cost = defaultdict(list), defaultdict(list), [], []
    for team in teams.values():
        anyone = replace(
            team[0], contracted_minutes=max(map(_budget, team)), blocked_days=set.intersection(*(set(worker.blocked_days) for worker in team)), fixed_shifts=[],
            avoided_areas=set.union(*(worker.avoided_areas for worker in team)), preferred_areas=set(), preferred_days=set(), preferred_band=None,
        )
        options = []
        for area_id in sorted(grids.keys() & set.union(*(set(worker.area_ids) for worker in team))):
            for points in grids[area_id]:
                for start, end in _possible_shifts(points, anyone, rules):
                    var, minutes = model.new_int_var(0, len(team), ""), anyone.counted(end - start)
                    options.append((var, area_id, start, end))
                    counts[area_id, start, end].append(var)
                    for point in points[bisect_left(points, start):bisect_left(points, end)]:
                        covering[area_id, point].append(var)
                    worked.append(minutes * var)
                    cost.append((_Weights.WORKED * minutes + _Weights.SHIFT + anyone.dislikes(area_id, start) * (end - start)) * var)
        limit(options, team)
        if not by_areas:
            for area_id in {area_id for _, area_id, *_ in options}:
                limit([option for option in options if option[1] == area_id], [worker for worker in team if area_id in worker.area_ids])

    cost += _coverage(model, areas, grids, covering)
    model.minimize(sum(cost))
    # Simplifying this model takes longer than solving it, and with minimums that give way it even hides the way to prove it.
    solver, status = _solve(model, min(1.0, seconds), simplify=False, alone=True)
    if status not in (cp_model.OPTIMAL, cp_model.INFEASIBLE):
        solver, status = _solve(model, seconds, patience=1.2 if by_areas else 0.6, simplify=False)
    if status not in SOLVED:
        return None, None
    shapes = {shape: sum(map(solver.value, variables)) for shape, variables in counts.items()}
    # What is left after the more important costs, rounded: how far below it could be.
    fewest = solver.value(sum(worked)) - max(0, solver.objective_value - solver.best_objective_bound) // _Weights.WORKED
    if all(worker.breaks_paid for worker in workers):
        fewest = max(fewest, sum(_missing_minutes([area], rules, []) for area in areas if not area.gives_way))
    return {shape: count for shape, count in shapes.items() if count}, _Bounds(fewest, solver.best_objective_bound)


def _coverage(model, areas, grids, covering):
    """The staff of every slot, within its limits. Returns the cost of what may stay uncovered and of its bumps."""
    cost = []
    for area in areas:
        for points in grids[area.id]:
            previous = None
            for start, end in zip(points, points[1:]):
                fewest, most = _others_working(area.other_shifts, start, end)
                staff, needed = sum(covering[area.id, start]), area.needed(start, end)
                if area.gives_way:
                    missing = model.new_int_var(0, needed, "")
                    model.add(staff + fewest + missing >= needed)
                    cost.append(_Weights.MISSING * (end - start) * missing)
                else:
                    model.add(staff + fewest >= needed)
                model.add(staff <= max(0, area.max_staff - most))
                if previous is not None:
                    change = model.new_int_var(0, area.max_staff + most + 1, "")
                    model.add(change >= staff + fewest - previous)
                    model.add(change >= previous - staff - fewest)
                    cost.append(_Weights.BUMP * change)
                previous = staff + fewest
    return cost


def _best_plan(areas, workers, rules, step, seconds, hint=(), shapes=None, wishes=True, patience=None, alone=False):
    """
    One variable per person and possible shift, with everything that the plan looks for. With `shapes`
    it only decides who does each of those shifts, and without `wishes` not even who should. Returns (solver status, assignments).
    """
    model = cp_model.CpModel()
    grids = {area.id: _grid(area, step) for area in areas}
    covering, candidates = defaultdict(list), defaultdict(list)
    choices, cost, minutes = [], [], {}
    for worker in workers:
        options = []
        for area_id in sorted(grids.keys() & worker.area_ids):
            for points in grids[area_id]:
                for start, end in _possible_shifts(points, worker, rules):
                    if shapes is not None and (area_id, start, end) not in shapes:
                        continue
                    var = model.new_bool_var("")
                    options.append((var, Assignment(worker.id, area_id, start, end)))
                    candidates[area_id, start, end].append(var)
                    if shapes is None:
                        for point in points[bisect_left(points, start):bisect_left(points, end)]:
                            covering[area_id, point].append(var)
        choices += options
        minutes[worker.id] = _one_at_a_time(model, worker, rules, options)
        cost += [(_Weights.WORKED * worker.counted(a.end - a.start) + _Weights.SHIFT + worker.dislikes(a.area_id, a.start) * (a.end - a.start)) * var for var, a in options]
        cost += _shortfall_terms(model, worker, minutes[worker.id])

    cost += _unfairness(model, workers, minutes)
    if shapes is None:
        cost += _coverage(model, areas, grids, covering)
    else:
        for shape, count in shapes.items():
            model.add(sum(candidates[shape]) == count)
    if wishes:
        model.minimize(sum(cost))
    if hint:
        hinted = {(item.worker_id, item.area_id, item.start, item.end) for item in hint}
        for var, a in choices:
            model.add_hint(var, (a.worker_id, a.area_id, a.start, a.end) in hinted)
    solver, status = _solve(model, seconds, patience, simplify=False, alone=alone)
    return status, [a for var, a in choices if solver.value(var)] if status in SOLVED else []


def _one_at_a_time(model, worker, rules, options):
    """The rules of a person for their possible shifts. Returns how many minutes of the contract they take."""
    for day in DAYS:
        model.add_at_most_one(var for var, a in options if a.day == day)
    # At any start time, at most one shift is going on or resting.
    for moment in {a.start for _, a in options}:
        model.add_at_most_one(var for var, a in options if a.start <= moment < a.end + rules.min_rest_minutes)
    model.add(sum(var for var, _ in options) <= _free_days(worker, rules))
    minutes = sum(worker.counted(a.end - a.start) * var for var, a in options)
    model.add(minutes <= _budget(worker))
    return minutes


def _shortfall_steps(worker):
    """
    [(from how many missing minutes, cost of each one)]. Each tenth of the contract that is missing costs
    more than the previous one, so nobody is left behind, and more in a larger contract, which goes first.
    """
    weight = _Weights.SHORTFALL * (10 + worker.contracted_minutes // 60)
    return [(worker.contracted_minutes * tenth // 10, weight) for tenth in range(10)]


def _shortfall_terms(model, worker, minutes):
    budget = _budget(worker)
    terms = []
    for limit, weight in _shortfall_steps(worker) if budget else ():
        excess = model.new_int_var(0, budget, "")
        model.add(excess >= budget - minutes - limit)
        terms.append(weight * excess)
    return terms


def _comparable(workers):
    """Pairs of consecutive sizes of contract, among people with the same areas and days: [(the smaller ones, the larger ones)]."""
    teams = defaultdict(lambda: defaultdict(list))
    for worker in workers:
        if worker.contracted_minutes:
            teams[frozenset(worker.area_ids), frozenset(worker.avoided_areas), frozenset(worker.blocked_days)][worker.contracted_minutes].append(worker)
    for team in teams.values():
        sizes = sorted(team)
        yield from ((team[small], team[large]) for small, large in zip(sizes, sizes[1:]))


def _unfairness(model, workers, minutes):
    """Whoever has a larger contract gets at least the same part of it, whenever it is possible."""
    terms = []
    for smaller, larger in _comparable(workers):
        part = model.new_int_var(0, 1000, "")  # in thousandths
        for worker in smaller:
            model.add((minutes[worker.id] + worker.contracted_minutes - _budget(worker)) * 1000 <= part * worker.contracted_minutes)
        for worker in larger:
            slack = model.new_int_var(0, worker.contracted_minutes, "")
            model.add((minutes[worker.id] + worker.contracted_minutes - _budget(worker) + slack + 1) * 1000 >= part * worker.contracted_minutes)
            terms.append(_Weights.UNFAIR * slack)
    return terms


def _cost(areas, workers, rules, plan, shared=True):
    """What _best_plan minimizes. Without `shared`, leaving out how the hours are shared out."""
    by_id = {worker.id: worker for worker in workers}
    worked = _worked_minutes(workers, plan)
    cost = sum(
        _Weights.WORKED * by_id[item.worker_id].counted(item.end - item.start) + _Weights.SHIFT
        + by_id[item.worker_id].dislikes(item.area_id, item.start) * (item.end - item.start)
        for item in plan
    )
    if shared:
        below = {worker.id: _budget(worker) - worked[worker.id] for worker in workers}
        cost += sum(_Costs.shortfall(worker, below[worker.id]) for worker in workers)
        cost += sum(_Costs.unfairness([(worker, below[worker.id]) for worker in smaller], [(worker, below[worker.id]) for worker in larger]) for smaller, larger in _comparable(workers))
    cost += _Weights.MISSING * _missing_minutes([area for area in areas if area.gives_way], rules, plan)
    return cost + _Weights.BUMP * sum(abs(b - a) for area in areas for staff in _staff(area, rules, plan) for a, b in zip(staff, staff[1:]))


class _Costs:
    """What Exchanges needs to know: the same rules and costs as _best_plan, for one shift or one person at a time."""

    def __init__(self, areas, workers, rules, step, plan):
        self.rules, self.areas = rules, {area.id: area for area in areas}
        self.anyone = workers[0]
        self.openings = {area.id: _grid(area, step) for area in areas}
        self.staff, self.limits = {}, {}  # (area, start of the opening) -> per slot: people, and (needed, most, minutes)
        for area in areas:
            for points in self.openings[area.id]:
                others = [_others_working(area.other_shifts, start, end) for start, end in zip(points, points[1:])]
                self.staff[area.id, points[0]] = [fewest for fewest, _ in others]
                self.limits[area.id, points[0]] = [
                    (area.needed(start, end), max(0, area.max_staff - most) + fewest, end - start)
                    for start, end, (fewest, most) in zip(points, points[1:], others)
                ]
        for item in plan:
            self._count((item.area_id, item.start, item.end), 1)

    def budget(self, worker):
        return _budget(worker)

    def free_days(self, worker):
        return _free_days(worker, self.rules)

    @staticmethod
    def comparable(workers):
        place = {id(worker): index for index, worker in enumerate(workers)}
        return [([place[id(worker)] for worker in smaller], [place[id(worker)] for worker in larger]) for smaller, larger in _comparable(workers)]

    def counted(self, shift):
        return self.anyone.counted(shift[2] - shift[1])

    def price(self, worker, shift):
        area_id, start, end = shift
        rest = self.rules.min_rest_minutes
        if (
            area_id not in worker.area_ids or start // MINUTES_PER_DAY in worker.blocked_days or self.counted(shift) > _budget(worker)
            or any(end + rest > other_start and other_end + rest > start for other_start, other_end in worker.fixed_shifts)
        ):
            return None
        return _Weights.WORKED * self.counted(shift) + _Weights.SHIFT + worker.dislikes(area_id, start) * (end - start)

    @staticmethod
    def shortfall(worker, below):
        return sum(weight * max(0, below - limit) for limit, weight in _shortfall_steps(worker))

    @staticmethod
    def unfairness(smaller, larger):
        """Of each person, how many minutes they are below their contract."""
        part = max(1 - below / worker.contracted_minutes for worker, below in smaller)
        return sum(_Weights.UNFAIR * max(0, round((part - 1) * worker.contracted_minutes + below) - 1) for worker, below in larger)

    def _points(self, area_id, moment):
        return next(points for points in self.openings[area_id] if points[0] <= moment < points[-1])

    def near(self, area_id, moment):
        return neighbours(self._points(area_id, moment), moment)

    def allows(self, area_id, start, end):
        """Whether a shift can have that length."""
        points = self._points(area_id, start)
        return end <= points[-1] and min(self.rules.min_shift_minutes, points[-1] - points[0]) <= end - start <= self.rules.max_shift_minutes and start < 7 * MINUTES_PER_DAY

    def similar(self, shift):
        area_id, start, end = shift
        points = self._points(area_id, start)
        starts, ends = neighbours(points, start), neighbours(points, end)
        options = [(area_id, start, moment) for moment in ends] + [(area_id, moment, end) for moment in starts]
        options += [(area_id, moment, moment + end - start) for moment in starts if moment + end - start in points]
        return [option for option in options if option[1] < points[-1] and self.allows(*option)]

    def _count(self, shift, people):
        points = self._points(shift[0], shift[1])
        staff = self.staff[shift[0], points[0]]
        for slot in range(bisect_left(points, shift[1]), bisect_left(points, shift[2])):
            staff[slot] += people

    def _opening_cost(self, area_id, start):
        """Of what may stay uncovered and of its bumps. None if somebody is missed, or there are too many."""
        staff, limits, gives_way = self.staff[area_id, start], self.limits[area_id, start], self.areas[area_id].gives_way
        cost = previous = 0
        for index, (people, (needed, most, minutes)) in enumerate(zip(staff, limits)):
            if people > most or (people < needed and not gives_way):
                return None
            if people < needed:
                cost += _Weights.MISSING * minutes * (needed - people)
            if index and people != previous:
                cost += _Weights.BUMP * abs(people - previous)
            previous = people
        return cost

    def replace(self, old, new):
        """Counts one instead of the other. Returns the change in the cost, or None, and then nothing changes."""
        key = old[0], self._points(old[0], old[1])[0]
        before = self._opening_cost(*key)
        self._count(old, -1)
        self._count(new, 1)
        after = self._opening_cost(*key)
        if after is None:
            self._count(new, -1)
            self._count(old, 1)
            return None
        return after - (before or 0)

    def copy(self):
        return {key: list(staff) for key, staff in self.staff.items()}

    def restore(self, copy):
        self.staff = {key: list(staff) for key, staff in copy.items()}


def _staff(area, rules, plan):
    """How many people there are in each slot of each opening."""
    shifts = [(item.start, item.end) for item in plan if item.area_id == area.id]
    for points in _grid(area, rules.fine_slot_minutes):
        change = defaultdict(int)
        for start, end in shifts:
            if points[0] <= start < points[-1]:
                change[start] += 1
                change[end] -= 1
        yield [now + _others_working(area.other_shifts, start, end)[0] for now, start, end in zip(accumulate(change[point] for point in points), points, points[1:])]


def _improve(areas, workers, rules, step, plan, bounds, seconds, end):
    """Returns (plan, whether there is no other with fewer hours). What is left until `end` is for sharing the shifts out."""
    def cost(item):
        return _cost(areas, workers, rules, item)

    def reached():
        return bounds is not None and bounds.reached_by(areas, workers, rules, plan)

    whole = False
    if not reached():
        deadline = monotonic() + seconds
        plan = _improve_by_groups(areas, workers, rules, step, plan, seconds, lambda found: bounds is not None and bounds.reached_by(areas, workers, rules, found))
        plan = _exchange(areas, workers, rules, step, plan, bounds)
        if not reached() and _options(areas, workers, rules, step) <= MAX_WHOLE_TEAM:
            status, found = _best_plan(areas, workers, rules, step, max(0.1, min(seconds / 4, deadline - monotonic())), hint=plan, patience=0.5)
            whole = status == cp_model.OPTIMAL
            if status in SOLVED:
                plan = min(plan, _exchange(areas, workers, rules, step, found, bounds), key=cost)
    elif cost(plan) - bounds.cost - _least_unshared(workers, bounds.hours) > 10 * _Weights.UNFAIR and _options(areas, workers, rules, step) <= SMALL_TEAM:
        # Other shifts, with the same hours, may share them out better.
        status, found = _best_plan(areas, workers, rules, step, max(0.1, min(seconds, 0.6)), hint=plan, patience=0.3)
        plan = min(plan, found, key=cost) if status in SOLVED else plan
    if whole:
        return plan, True
    if bounds is not None:
        plan = _share_better(areas, workers, rules, step, plan, bounds, end)
    else:
        return plan, False
    # Few hours prove nothing if they are few because somebody of management is missing.
    complete = not _missing_minutes([area for area in areas if area.gives_way], rules, plan)
    return plan, reached() or (complete and sum(_worked_minutes(workers, plan).values()) <= bounds.hours)


def _share_better(areas, workers, rules, step, plan, bounds, end):
    """
    The same shifts, and who does each one decided at once. Exchanging them stops where only a change among many
    people would give them more of what they prefer. Without knowing the shifts this would take much longer.
    """
    def cost(item):
        return _cost(areas, workers, rules, item)

    seconds = min(3.0, end - monotonic())
    if seconds < 0.2:
        return plan
    by_id = {worker.id: worker for worker in workers}
    unmet = sum(
        by_id[item.worker_id].dislikes(item.area_id, item.start) * (item.end - item.start)
        for item in plan if item.area_id not in by_id[item.worker_id].avoided_areas
    )
    if min(unmet, cost(plan) - bounds.cost - _least_unshared(workers, bounds.hours)) < WORTH_SHARING:
        return plan
    shapes = Counter((item.area_id, item.start, item.end) for item in plan)
    status, found = _best_plan(areas, workers, rules, step, seconds, hint=plan, shapes=shapes, patience=1)
    return min(plan, found, _exchange(areas, workers, rules, step, found, bounds), key=cost) if status in SOLVED else plan


def _options(areas, workers, rules, step):
    """How many shifts there are to choose from, counting each person's."""
    grids = [(area.id, points) for area in areas for points in _grid(area, step)]
    return sum(sum(1 for _ in _possible_shifts(points, worker, rules)) for worker in workers for area_id, points in grids if area_id in worker.area_ids)


def _improve_by_groups(areas, workers, rules, step, plan, seconds, enough):
    """
    Decides again the shifts of a few people while the others keep theirs, over and over, until the plan is
    `enough`. Exchanging the shifts that there already are is not for here: _exchange does it much faster.
    """
    chance = Random(1)  # noqa: S311 - only the order of the search, always the same
    deadline = monotonic() + seconds
    cost = _cost(areas, workers, rules, plan)
    giving_way = [area for area in areas if area.gives_way]
    size, failures, improved = 2, 0, monotonic()
    # Closing a gap that may stay takes more tries than the rest, and it is worth much more.
    patience = 3 if _missing_minutes(giving_way, rules, plan) else 1.5
    while size <= min(5, len(workers)) and monotonic() < min(deadline, improved + patience) and not enough(plan):
        group = _group(chance, areas, workers, rules, plan, size)
        ids = {worker.id for worker in group}
        kept = [item for item in plan if item.worker_id not in ids]
        current = [item for item in plan if item.worker_id in ids]
        group_areas = [
            replace(area, other_shifts=area.other_shifts + [(item.start, item.end) for item in kept if item.area_id == area.id])
            for area in areas if any(area.id in worker.area_ids for worker in group)
        ]
        status, found = _best_plan(group_areas, group, rules, step, min(0.5, max(0.1, deadline - monotonic())), hint=current, alone=True)
        found_cost = _cost(areas, workers, rules, kept + found) if status in SOLVED else cost
        if found_cost < cost - _Weights.WORKED:
            failures, improved = 0, monotonic()
        else:
            failures += 1
        if found_cost < cost:
            plan, cost = kept + found, found_cost
        if failures > 3 + len(workers) // 2:
            size, failures = size + 1, 0
    return plan


def _group(chance, areas, workers, rules, plan, size):
    """People who could do each other's work. Most of the times, around somebody who is out of their role or can help where people are missing."""
    turn, first = chance.random(), None
    if turn < 0.4:
        by_id = {worker.id: worker for worker in workers}
        away = sorted({item.worker_id for item in plan if item.area_id in by_id[item.worker_id].avoided_areas})
        first = by_id[chance.choice(away)] if away else None
    elif turn < 0.8:
        short = {area_id for area_id, *_ in uncovered(areas, rules, plan)}
        first = chance.choice([worker for worker in workers if worker.area_ids & short] or workers)
    first = first or chance.choice(workers)
    others = [worker for worker in workers if worker is not first and worker.area_ids & first.area_ids]
    return [first] + chance.sample(others, min(size - 1, len(others)))


def _without_the_unneeded(areas, rules, plan):
    """Takes away the shifts without which everything stays covered, the shortest first."""
    for item in sorted(plan, key=lambda item: item.end - item.start):
        rest = [other for other in plan if other is not item]
        if _missing_minutes(areas, rules, rest) == 0:
            plan = rest
    return plan


def _explain(areas, workers, rules, known_missing, seconds):
    """The uncovered hours of the best attempt at a week that is known to be impossible."""
    def missing(plan):
        return _missing_minutes(areas, rules, plan)

    if not workers:
        return _gaps(areas, workers, rules, [])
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
            best = _cover_by_groups(areas, workers, rules, rules.slot_minutes, best, seconds, known_missing)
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


def _cover_by_groups(areas, workers, rules, grid, plan, seconds, target=0):
    """Plans a few workers again while the others keep their shifts, over and over, until less than `target` is left uncovered."""
    chance = Random(1)  # noqa: S311 - only the order of the search, always the same
    deadline = monotonic() + seconds
    cost = _missing_minutes(areas, rules, plan)
    size, failures = 2, 0
    while cost > target and size <= min(4, len(workers)) and monotonic() < deadline:
        short = {area_id for area_id, *_ in uncovered(areas, rules, plan)}
        candidates = [worker for worker in workers if worker.area_ids & short] or workers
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
        found = _WeekModel(group_areas, group, rules, grid).cover_the_most(current, min(1.5, max(0.1, deadline - monotonic())), 0)

        found_cost = _missing_minutes(areas, rules, kept + found)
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


def _worked_minutes(workers, plan):
    by_id = {worker.id: worker for worker in workers}
    worked = defaultdict(int)
    for item in plan:
        worked[item.worker_id] += by_id[item.worker_id].counted(item.end - item.start)
    return worked


class _Watch(cp_model.CpSolverSolutionCallback):
    """Stops a search that has not found anything better for a while, or as soon as what it has is `enough`(objective, bound)."""

    def __init__(self, solver, patience, enough):
        super().__init__()
        self.solver, self.patience, self.enough = solver, patience, enough
        self.latest, self.finished = None, Event()

    def on_solution_callback(self):
        self.latest = monotonic()
        if self.enough and self.enough(self.objective_value, self.best_objective_bound):
            self.stop_search()

    def __enter__(self):
        self.thread = Thread(target=self._wait, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.finished.set()
        self.thread.join()

    def _wait(self):
        while not self.finished.wait(0.02):
            if self.latest and monotonic() - self.latest > self.patience:
                self.solver.stop_search()


def _solve(model, seconds, patience=None, enough=None, simplify=True, alone=False):
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = seconds
    solver.parameters.num_workers = 1 if alone else min(8, os.cpu_count() or 1)
    solver.parameters.cp_model_presolve = simplify
    solver.parameters.random_seed = 1
    # In weeks open around the clock, looking for ways to simplify the model took longer than solving it.
    solver.parameters.find_big_linear_overlap = False
    solver.parameters.presolve_inclusion_work_limit = 1_000_000
    if patience is None:
        return solver, solver.solve(model)
    with _Watch(solver, patience, enough) as watch:
        return solver, solver.solve(model, watch)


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
    schedule with full coverage will do; "coverage" allows uncovered hours and looks for the fewest.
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

        _one_at_a_time(model, worker, rules, options)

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
    solver, status = _solve(model, seconds, patience=1 if goal else None)
    return status, [a for var, a in choices if solver.value(var)] if status in SOLVED else []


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

        unpaid = [] if worker.breaks_paid else [term for _, _, slots in duties for term in self._unpaid_breaks(slots)]
        model.add(sum((end - start) * working for start, end, working, _ in everything) - sum(unpaid) <= _budget(worker))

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

    def search(self, seconds, patience=None):
        """Returns (solver status, assignments): infeasible means proven impossible on this grid."""
        solver, status = _solve(self.model, seconds, patience)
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
        status, found = self.search(seconds, patience=1)
        return found if status in SOLVED else plan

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

    def _chosen(self, solver):
        chosen = []
        for worker_id, area_id, slots in self.duties:
            for start, end, working, starts in slots:
                if solver.value(starts):
                    chosen.append(Assignment(worker_id, area_id, start, end))
                elif solver.value(working):
                    chosen[-1].end = end
        return chosen
