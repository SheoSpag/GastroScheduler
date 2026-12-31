"""
Improves a week by exchanging shifts between people, and by moving the hour at which one takes over from another.

It looks for the same as the solver (see _Weights in scheduler.py) and keeps the same rules, but it tries small changes
one after another in plain Python. People with the same contract and the same areas are interchangeable, and that is
what a solver loses its time with: proving that one of the many equal weeks is not better than the others. Here
it does not matter, and a branch of sixty people takes some tenths of a second.

A shift is (area id, start, end). Nothing here depends on how busy the computer is, except where it is stopped.
"""
from bisect import bisect_left
from random import Random
from time import monotonic

DAYS = range(7)
MINUTES_PER_DAY = 24 * 60


class Exchanges:
    """`week` knows the areas and what everything costs: see _Costs in scheduler.py."""

    def __init__(self, week, workers, rules):
        self.week, self.workers, self.rules = week, workers, rules
        self.rest = rules.min_rest_minutes
        self.budget = [week.budget(worker) for worker in workers]
        self.free_days = [week.free_days(worker) for worker in workers]
        self.at = [{} for _ in workers]  # per person: day -> shift
        self.minutes = [0] * len(workers)
        self._prices = [{} for _ in workers]
        self._below = [{} for _ in workers]
        self.pairs = week.comparable(workers)  # [(who has the smaller contract, who has the larger one)], as positions
        self.pairs_of = [[number for number, pair in enumerate(self.pairs) if index in pair[0] or index in pair[1]] for index in range(len(workers))]
        self.unfair = [0] * len(self.pairs)

    # What each thing costs

    def price(self, index, shift):
        """What it costs that this person does this shift, or None if they never could."""
        prices = self._prices[index]
        if shift not in prices:
            prices[shift] = self.week.price(self.workers[index], shift)
        return prices[shift]

    def below(self, index, minutes):
        """What it costs that this person is that far from their contract."""
        costs = self._below[index]
        if minutes not in costs:
            costs[minutes] = self.week.shortfall(self.workers[index], self.budget[index] - minutes)
        return costs[minutes]

    def _pair_cost(self, number, changed):
        smaller, larger = self.pairs[number]
        minutes = lambda index: changed.get(index, self.minutes[index])
        return self.week.unfairness([(self.workers[index], self.budget[index] - minutes(index)) for index in smaller], [(self.workers[index], self.budget[index] - minutes(index)) for index in larger])

    def _fairness(self, changed):
        """How much more unfair it gets when the minutes of those people change. Returns also the new cost of each pair."""
        costs = {number: self._pair_cost(number, changed) for number in {number for index in changed for number in self.pairs_of[index]}}
        return sum(cost - self.unfair[number] for number, cost in costs.items()), costs

    # Changes

    def _fits(self, index, shifts, minutes):
        """Whether somebody can do all of this: {day: shift}."""
        if minutes > self.budget[index] or len(shifts) > self.free_days[index]:
            return False
        previous = None
        for day in sorted(shifts):
            _, start, end = shifts[day]
            if previous is not None and start < previous + self.rest:
                return False
            previous = end
        return True

    def change(self, changes, extra=0, limit=0):
        """
        Does [(person, day, shift or None)] if nobody breaks a rule and it costs less than `limit`, counting what
        it costs elsewhere (`extra`). Returns whether it did it.
        """
        week, cost, plans, minutes = self.week, extra, {}, {}
        for index, day, shift in changes:
            if index not in plans:
                plans[index], minutes[index] = dict(self.at[index]), self.minutes[index]
            old = plans[index].pop(day, None)
            if old is not None:
                cost -= self.price(index, old)
                minutes[index] -= week.counted(old)
            if shift is not None:
                price = self.price(index, shift)
                if price is None:
                    return False
                cost += price
                minutes[index] += week.counted(shift)
                plans[index][day] = shift
        moved = {index: value for index, value in minutes.items() if value != self.minutes[index]}
        for index, value in moved.items():
            if value > self.budget[index]:
                return False
            cost += self.below(index, value) - self.below(index, self.minutes[index])
        fairness, pairs = self._fairness(moved) if moved else (0, {})
        if cost + fairness >= limit or not all(self._fits(index, plan, minutes[index]) for index, plan in plans.items()):
            return False
        for index, plan in plans.items():
            self.at[index], self.minutes[index] = plan, minutes[index]
        for number, value in pairs.items():
            self.unfair[number] = value
        self.cost += cost + fairness
        return True

    # The first week

    def start(self, plan):
        """`plan`: [(position of the person, shift)], which keeps every rule."""
        for index, shift in plan:
            self.at[index][shift[1] // MINUTES_PER_DAY] = shift
            self.minutes[index] += self.week.counted(shift)
        self.recount()

    def recount(self):
        self.unfair = [self._pair_cost(number, {}) for number in range(len(self.pairs))]
        self.cost = sum(self.unfair) + sum(self.below(index, self.minutes[index]) + sum(self.price(index, shift) for shift in self.at[index].values()) for index in range(len(self.workers)))

    def hand_out(self, shifts, deadline):
        """Finds somebody for every one of these shifts, moving others if needed. Returns those for whom there was nobody."""
        self.recount()
        able = lambda shift: sum(self.price(index, shift) is not None for index in range(len(self.workers)))
        few = {shift: able(shift) for shift in set(shifts)}
        waiting = sorted(shifts, key=lambda shift: (few[shift], shift[1] - shift[2], shift))
        left = []
        for shift in waiting:
            if not self._give(shift):
                left.append(shift)
        return [shift for shift in left if not self._make_room(shift, set(), 4, deadline)]

    def _give(self, shift, but=()):
        """To whoever it suits best."""
        day, best = shift[1] // MINUTES_PER_DAY, None
        for index in range(len(self.workers)):
            price = self.price(index, shift)
            if price is None or index in but or day in self.at[index]:
                continue
            minutes = self.minutes[index] + self.week.counted(shift)
            if minutes > self.budget[index] or not self._fits(index, {**self.at[index], day: shift}, minutes):
                continue
            cost = price + self.below(index, minutes) - self.below(index, self.minutes[index])
            if best is None or cost < best[0]:
                best = cost, index
        return best is not None and self.change([(best[1], day, shift)], limit=float("inf"))

    def _make_room(self, shift, seen, depth, deadline):
        """Somebody leaves one of their shifts to do this one, and another person takes the one that they left."""
        if self._give(shift, seen):
            return True
        if depth == 0 or monotonic() > deadline:
            return False
        day = shift[1] // MINUTES_PER_DAY
        for index in sorted(range(len(self.workers)), key=lambda index: self.minutes[index] - self.budget[index]):
            if index in seen or self.price(index, shift) is None:
                continue
            for other, left in sorted(self.at[index].items()):
                if day in self.at[index] and other != day:
                    continue
                before = self.at[index]
                if not self.change([(index, other, None), (index, day, shift)], limit=float("inf")):
                    continue
                if self._make_room(left, seen | {index}, depth - 1, deadline):
                    return True
                if self.at[index] is not before:
                    self.change([(index, day, None), (index, other, left)], limit=float("inf"))
        return False

    # Making it better

    def improve(self, deadline, enough=None, patience=30, seed=1):
        """Until nothing makes it better, and then again from a week that is a bit worse. It stops when it costs `enough`."""
        chance = Random(seed)  # noqa: S311 - only the order of the search, always the same
        enough = float("-inf") if enough is None else enough + 1
        self._descend(deadline)
        best, keep, failures = self.cost, self._copy(), 0
        while best > enough and failures < patience and monotonic() < deadline:
            self._shake(chance)
            self._descend(deadline)
            if self.cost < best:
                best, keep, failures = self.cost, self._copy(), 0
            else:
                failures += 1
                self._restore(keep)
        return self

    def _copy(self):
        return [dict(plan) for plan in self.at], list(self.minutes), list(self.unfair), self.cost, self.week.copy()

    def _restore(self, copy):
        self.at, self.minutes, self.unfair, self.cost = [dict(plan) for plan in copy[0]], list(copy[1]), list(copy[2]), copy[3]
        self.week.restore(copy[4])

    def _shake(self, chance):
        people = range(len(self.workers))
        for _ in range(3 + len(self.workers) // 6):
            one, other, day = chance.choice(people), chance.choice(people), chance.choice(DAYS)
            if one != other:
                self._swap(one, other, day, day, limit=float("inf"))

    def _descend(self, deadline):
        moves = (self._same_day, self._handovers, self._two_days, self._other_hours)
        idle = 0
        while idle < len(moves):
            for move in moves:
                if monotonic() > deadline:
                    return
                idle = 0 if move() else idle + 1
                if idle >= len(moves):
                    return

    def _swap(self, one, other, day, other_day, limit=-1):
        """What `one` does on `day` and what `other` does on `other_day` change hands."""
        first, second = self.at[one].get(day), self.at[other].get(other_day)
        if first == second:
            return False
        if day == other_day:
            return self.change([(one, day, second), (other, day, first)], limit=limit)
        if day in self.at[other] or other_day in self.at[one]:
            return False
        return self.change([(one, day, None), (other, day, first), (other, other_day, None), (one, other_day, second)], limit=limit)

    def _same_day(self):
        better = False
        people = range(len(self.workers))
        for day in DAYS:
            for one in people:
                if day in self.at[one]:
                    for other in people:
                        if other != one and (other > one or day not in self.at[other]) and self._swap(one, other, day, day):
                            better = True
                            if day not in self.at[one]:
                                break
        return better

    def _two_days(self):
        better = False
        people = range(len(self.workers))
        for one in people:
            for day in list(self.at[one]):
                for other in people:
                    if other == one or day not in self.at[one] or day in self.at[other] or self.price(other, self.at[one][day]) is None:
                        continue
                    for other_day in list(self.at[other]):
                        if other_day not in self.at[one] and self.price(one, self.at[other][other_day]) is not None and self._swap(one, other, day, other_day):
                            better = True
                            break
        return better

    def _handovers(self):
        """Where one leaves and another one takes over, it happens earlier or later."""
        starting = {}
        for index, plan in enumerate(self.at):
            for day, (area, start, _) in plan.items():
                starting.setdefault((area, start), []).append((index, day))
        return sum([self._hand_over(one, day, starting) for one, plan in enumerate(self.at) for day in list(plan)]) > 0

    def _hand_over(self, one, day, starting):
        area, start, end = self.at[one].get(day, (None, None, None))
        for other, other_day in starting.get((area, end), ()):
            after = self.at[other].get(other_day)
            if other == one or after is None or after[:2] != (area, end):
                continue
            for moment in self.week.near(area, end):
                new_day = moment // MINUTES_PER_DAY
                if (new_day == other_day or new_day not in self.at[other]) and self.week.allows(area, start, moment) and self.week.allows(area, moment, after[2]) and self.change(
                    [(one, day, (area, start, moment)), (other, other_day, None), (other, new_day, (area, moment, after[2]))], limit=-1,
                ):
                    return True
        return False

    def _other_hours(self):
        """One shift starts or ends at another time, as long as nobody is missed."""
        better = False
        for index in range(len(self.workers)):
            for day in list(self.at[index]):
                shift = self.at[index][day]
                for new in self.week.similar(shift):
                    if new[1] // MINUTES_PER_DAY != day or self.price(index, new) is None:
                        continue
                    extra = self.week.replace(shift, new)
                    if extra is None:
                        continue
                    if self.change([(index, day, new)], extra=extra, limit=-1):
                        better, shift = True, new
                    else:
                        self.week.replace(new, shift)
        return better


def neighbours(points, moment, reach=2):
    """The times around that one at which a shift may also start or end."""
    place = bisect_left(points, moment)
    return [points[index] for index in range(max(0, place - reach), min(len(points), place + reach + 1)) if index != place]
