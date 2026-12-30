from datetime import date, datetime, time

import pytest

from app.utils.shift_rules import open_intervals
from tests.conftest import TODAY

MONDAY = "2027-01-04"
URL = "/branch/1/schedule/generate"


@pytest.fixture
def branch(client):
    """A branch with one area open from 10 to 18 and three employees who can work in it."""
    client.post("/branch/", json={"address": "Fake Street 123", "company_id": 1})
    client.post("/area/", json={"opening_time": "10:00:00", "closing_time": "18:00:00", "minimum_staff": 1, "maximum_staff": 2, "name": "Bar", "branch_id": 1})
    client.post("/role/", json={"name": "Bartender", "area_id": 1})
    for number in range(1, 4):
        client.post("/employee/", json={"name": f"Employee {number}", "hourly_wage": 10.0, "monthly_hours": 120, "branch_id": 1})
        client.post(f"/employee/{number}/role/1")
    return client


def shift(day=MONDAY, start="10:00:00", end="16:00:00", **kwargs):
    return {"start_date_time": f"{day}T{start}", "end_date_time": f"{day}T{end}", "date": day, "role_id": 1, "employee_id": 1, **kwargs}


def test_generate_saves_a_schedule_that_respects_locks(branch):
    branch.post("/lock/", json={"locked_date": MONDAY, "employee_id": 1})
    branch.post("/lock/", json={"locked_date": MONDAY, "employee_id": 2})

    response = branch.post(URL, json={"week_start": MONDAY})

    assert response.status_code == 201
    body = response.json()
    assert {s["employee_id"] for s in body["shifts"] if s["date"] == MONDAY} == {3}
    assert {s["date"] for s in body["shifts"]} == {f"2027-01-{day:02}" for day in range(4, 11)}
    assert all(e["assigned_hours"] <= e["contracted_hours"] for e in body["employees"])
    assert len(branch.get("/shift/").json()) == len(body["shifts"])


def test_generate_only_replaces_when_asked(branch):
    first = branch.post(URL, json={"week_start": MONDAY}).json()
    branch.post(URL, json={"week_start": "2027-01-11"})

    assert branch.post(URL, json={"week_start": MONDAY}).status_code == 409

    second = branch.post(URL, json={"week_start": MONDAY, "replace_existing": True})
    assert second.status_code == 201

    dates = [s["date"] for s in branch.get("/shift/").json()]
    assert sum(d < "2027-01-11" for d in dates) == len(second.json()["shifts"])
    assert any(d >= "2027-01-11" for d in dates)
    assert first["week_start"] == MONDAY


def test_infeasible_week_explains_why_and_keeps_existing_shifts(branch):
    branch.post(URL, json={"week_start": MONDAY})
    before = branch.get("/shift/").json()
    for employee_id in (1, 2, 3):
        branch.post("/lock/", json={"locked_date": "2027-01-06", "employee_id": employee_id})

    response = branch.post(URL, json={"week_start": MONDAY, "replace_existing": True})

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["missing_staff_hours"] == 8
    assert error["gaps"] == [{
        "area_id": 1, "area": "Bar", "start": "2027-01-06T10:00:00", "end": "2027-01-06T18:00:00",
        "missing_staff": 1, "employees_who_could_cover": 0,
    }]
    assert branch.get("/shift/").json() == before


def test_generate_rejects_invalid_requests(branch):
    assert branch.post(URL, json={"week_start": "2027-01-05"}).status_code == 422
    assert branch.post("/branch/99/schedule/generate", json={"week_start": MONDAY}).status_code == 404
    branch.post("/branch/", json={"address": "No areas 1", "company_id": 1})
    assert branch.post("/branch/2/schedule/generate", json={"week_start": MONDAY}).status_code == 422


def test_generate_defaults_to_next_monday(branch):
    week_start = date.fromisoformat(branch.post(URL, json={}).json()["week_start"])
    assert week_start.weekday() == 0
    assert 0 < (week_start - TODAY).days <= 7


@pytest.mark.parametrize("data, status_code", [
    (shift(end="10:00:00"), 422),  # empty shift
    (shift(date="2027-01-05"), 422),  # date different from the start
    (shift(start="09:00:00"), 422),  # before opening
    (shift(end="19:00:00"), 422),  # too long and after closing
    (shift(start="10:00:00Z", end="16:00:00Z"), 422),  # with a UTC offset
    (shift(day="2027-01-05"), 409),  # blocked day
    (shift(), 201),
])
def test_manual_shift_rules(branch, data, status_code):
    branch.post("/lock/", json={"locked_date": "2027-01-05", "employee_id": 1})
    assert branch.post("/shift/", json=data).status_code == status_code


def test_manual_shift_needs_rest(branch):
    branch.patch("/area/1", json={"opening_time": "00:00:00", "closing_time": "00:00:00"})
    late = shift(start="17:00:00", end="23:00:00")
    early = shift(day="2027-01-05", start="08:00:00", end="12:00:00")
    assert branch.post("/shift/", json=late).status_code == 201
    assert branch.post("/shift/", json=early).status_code == 409


def test_update_shift_applies_the_rules(branch):
    branch.post("/shift/", json=shift())
    branch.post("/lock/", json={"locked_date": "2027-01-05", "employee_id": 1})

    assert branch.patch("/shift/1", json={"end_date_time": "2020-01-01T00:00:00"}).status_code == 422
    blocked = {"start_date_time": "2027-01-05T10:00:00", "end_date_time": "2027-01-05T14:00:00"}
    assert branch.patch("/shift/1", json=blocked).status_code == 409

    moved = {"start_date_time": "2027-01-06T10:00:00", "end_date_time": "2027-01-06T14:00:00"}
    response = branch.patch("/shift/1", json=moved)
    assert response.status_code == 200
    assert response.json()["date"] == "2027-01-06"


def test_update_area_rejects_minimum_above_maximum(branch):
    assert branch.patch("/area/1", json={"minimum_staff": 9}).status_code == 422
    assert branch.get("/area/1").json()["minimum_staff"] == 1


class Hours:
    def __init__(self, start, end, is_closed=False):
        self.opening_time = self.opening = time(start)
        self.closing_time = self.closing = time(end)
        self.is_closed = is_closed


@pytest.mark.parametrize("area, day, expected", [
    ((0, 0), (0, 0), (0, 24)),  # nothing configured
    ((10, 18), (0, 0), (10, 18)),
    ((0, 0), (9, 23), (9, 23)),
    ((8, 20), (10, 23), (10, 20)),  # the narrowest wins
    ((18, 2), (10, 1), (18, 25)),  # both close after midnight
    ((0, 4), (18, 2), (0, 2)),  # only open after midnight, in the branch's previous opening
])
def test_open_intervals(area, day, expected):
    settings = {week_day: Hours(*day) for week_day in range(7)}
    intervals = open_intervals(Hours(*area), settings, range(7))
    assert intervals == [((24 * d + expected[0]) * 60, (24 * d + expected[1]) * 60) for d in range(7)]


def test_an_opening_never_overlaps_the_previous_one():
    settings = {week_day: Hours(10, 18) for week_day in range(7)}
    settings[0], settings[1] = Hours(10, 6), Hours(5, 13)
    assert open_intervals(Hours(0, 0), settings, range(2)) == [(10 * 60, 29 * 60), (29 * 60, 37 * 60)]


def test_generated_night_shifts_are_valid_manual_shifts(branch):
    branch.patch("/area/1", json={"opening_time": "18:00:00", "closing_time": "06:00:00"})
    for number in (4, 5):
        branch.post("/employee/", json={"name": f"Employee {number}", "hourly_wage": 10.0, "monthly_hours": 160, "branch_id": 1})
        branch.post(f"/employee/{number}/role/1")

    response = branch.post(URL, json={"week_start": MONDAY})

    assert response.status_code == 201
    shifts = response.json()["shifts"]
    assert all(s["date"] == s["start_date_time"][:10] for s in shifts)
    assert len({(s["employee_id"], s["date"]) for s in shifts}) == len(shifts)
    for s in shifts:
        assert branch.patch(f"/shift/{s['id']}", json={}).status_code == 200


def test_area_that_never_opens_is_reported(branch):
    for week_day in range(7):
        branch.patch(f"/branch/1/settings/{week_day}", json={"opening": "20:00:00", "closing": "23:00:00"})
    response = branch.post(URL, json={"week_start": MONDAY})
    assert response.status_code == 422
    assert "never opens" in response.json()["error"]


@pytest.mark.parametrize("week_start", ["0001-01-01", "9999-12-27"])
def test_week_out_of_range(branch, week_start):
    assert branch.post(URL, json={"week_start": week_start}).status_code == 422


def test_values_out_of_range(branch):
    assert branch.get("/branch/99999999999999999999").status_code == 422
    assert branch.post("/employee/", json={"name": "X", "hourly_wage": 1, "monthly_hours": 10**20, "branch_id": 1}).status_code == 422
    assert branch.post("/shift/", json=shift(day="0001-01-01")).status_code == 422
    assert branch.post("/shift/", json=shift(day="9999-12-31")).status_code == 422


def test_last_week_accepted_can_be_read_back(branch):
    # Its last days are after the limit for new dates.
    assert branch.post(URL, json={"week_start": "2099-12-28"}).status_code == 201
    assert branch.get("/shift/").status_code == 200


def test_rest_counts_the_seconds(branch):
    branch.patch("/area/1", json={"opening_time": "08:00:00", "closing_time": "22:00:00"})
    late = shift(day="2027-01-03", start="17:00:00", end="21:00:30")
    assert branch.post("/shift/", json=late).status_code == 201
    for number in (4, 5, 6):
        branch.post("/employee/", json={"name": f"Employee {number}", "hourly_wage": 10.0, "monthly_hours": 160, "branch_id": 1})
        branch.post(f"/employee/{number}/role/1")
    response = branch.post(URL, json={"week_start": MONDAY})
    assert response.status_code == 201
    first = [s for s in response.json()["shifts"] if s["employee_id"] == 1 and s["date"] == MONDAY]
    assert all(s["start_date_time"] >= f"{MONDAY}T08:00:30" for s in first)


def test_sunday_opening_that_ends_too_late_is_explained(branch):
    branch.patch("/area/1", json={"opening_time": "20:00:00", "closing_time": "08:00:00"})
    response = branch.post(URL, json={"week_start": MONDAY})
    assert response.status_code == 422
    assert "Sunday" in response.json()["error"]


def test_a_day_without_settings_does_not_limit_or_reopen_the_area():
    # Only Sunday has branch hours, and it closes at 22:00.
    intervals = open_intervals(Hours(18, 2), {6: Hours(12, 22)}, range(7))
    assert intervals[5] == ((5 * 24 + 18) * 60, (6 * 24 + 2) * 60)
    assert intervals[6:] == [((6 * 24 + 18) * 60, (6 * 24 + 22) * 60)]


def test_a_closed_day_has_no_opening():
    # Tuesday is closed. What opened on Monday still ends at its time, and nothing opens on Tuesday.
    def closed_on_tuesday(start, end):
        return {day: Hours(start, end, is_closed=day == 1) for day in range(7)}

    assert open_intervals(Hours(0, 0), closed_on_tuesday(18, 2), range(3)) == [(18 * 60, 26 * 60), ((48 + 18) * 60, (48 + 26) * 60)]
    assert open_intervals(Hours(0, 0), closed_on_tuesday(0, 0), range(3)) == [(0, 24 * 60), (48 * 60, 72 * 60)]
    assert open_intervals(Hours(18, 2), closed_on_tuesday(10, 1), range(3)) == [(18 * 60, 25 * 60), ((48 + 18) * 60, (48 + 25) * 60)]
    assert open_intervals(Hours(18, 2), closed_on_tuesday(0, 0), range(3)) == [(18 * 60, 26 * 60), ((48 + 18) * 60, (48 + 26) * 60)]
    # Without the hours of Tuesday, those of an area cannot go beyond the closing time of Monday
    assert open_intervals(Hours(18, 2), closed_on_tuesday(8, 0), range(1)) == [(18 * 60, 24 * 60)]
    # Seen from Tuesday, as manual shifts do
    assert open_intervals(Hours(0, 0), closed_on_tuesday(18, 2), range(-1, 2), 1) == [(-6 * 60, 2 * 60), ((24 + 18) * 60, (24 + 26) * 60)]


def test_nothing_is_planned_on_a_closed_day(branch):
    response = branch.patch("/branch/1/settings/1", json={"is_closed": True})
    assert (response.status_code, response.json()["is_closed"]) == (200, True)
    assert [day["is_closed"] for day in branch.get("/branch/1/settings/").json()] == [False, True] + [False] * 5

    body = branch.post(URL, json={"week_start": MONDAY}).json()
    assert {s["date"] for s in body["shifts"]} == {f"2027-01-{day:02}" for day in range(4, 11)} - {"2027-01-05"}

    # Another week, so that it is only rejected because of the day
    response = branch.post("/shift/", json=shift(day="2027-01-12"))
    assert (response.status_code, response.json()) == (422, {"error": "The shift is outside the working hours of the area"})
    branch.patch("/branch/1/settings/1", json={"is_closed": False})
    assert branch.post("/shift/", json=shift(day="2027-01-12")).status_code == 201


def test_the_opening_before_a_closed_day_can_be_worked_until_it_ends(branch):
    branch.patch("/area/1", json={"opening_time": "18:00", "closing_time": "04:00"})
    branch.patch("/branch/1/settings/1", json={"is_closed": True})
    after_midnight = {"start_date_time": "2027-01-05T00:00:00", "end_date_time": "2027-01-05T04:00:00"}
    assert branch.post("/shift/", json=shift(day="2027-01-05", **after_midnight)).status_code == 201
    evening = {"start_date_time": "2027-01-05T18:00:00", "end_date_time": "2027-01-05T22:00:00"}
    assert branch.post("/shift/", json={**shift(day="2027-01-05", **evening), "employee_id": 2}).status_code == 422


def test_a_branch_that_is_closed_every_day(branch):
    for week_day in range(7):
        branch.patch(f"/branch/1/settings/{week_day}", json={"is_closed": True})
    response = branch.post(URL, json={"week_start": MONDAY})
    assert (response.status_code, response.json()) == (422, {"error": "Area 'Bar' never opens: the branch is closed every day"})


def test_an_area_that_needs_nobody_may_never_open(branch):
    branch.post("/area/", json={"opening_time": "20:00", "closing_time": "22:00", "minimum_staff": 0, "maximum_staff": 2, "name": "Terrace", "branch_id": 1})
    for week_day in range(7):
        branch.patch(f"/branch/1/settings/{week_day}", json={"opening": "09:00", "closing": "19:00"})
    assert branch.post(URL, json={"week_start": MONDAY}).status_code == 201


def test_only_a_few_schedules_at_the_same_time(branch):
    from app.crud import schedule
    # Those of others, up to the limit, and one of the same company
    for others in ([2, 3], [1]):
        assert len(others) <= schedule.MAX_SIMULTANEOUS
        schedule._generating.extend(others)
        try:
            response = branch.post(URL, json={"week_start": MONDAY})
            assert response.status_code == 429
            assert response.json() == {"error": "The server is busy generating other schedules. Try again in a minute"}
        finally:
            schedule._generating.clear()
    # Neither a success nor an error keeps the place
    for _ in range(schedule.MAX_SIMULTANEOUS + 1):
        assert branch.post(URL, json={"week_start": MONDAY, "replace_existing": True}).status_code == 201
    for employee_id in (1, 2, 3):
        branch.post("/lock/", json={"locked_date": "2027-01-06", "employee_id": employee_id})
    for _ in range(schedule.MAX_SIMULTANEOUS + 1):
        assert branch.post(URL, json={"week_start": MONDAY, "replace_existing": True}).status_code == 422


def test_the_hours_of_each_person_include_the_shifts_that_were_kept(branch):
    branch.post("/shift/", json=shift(is_pinned=True))

    body = branch.post(URL, json={"week_start": MONDAY, "replace_existing": True}).json()

    hours = dict.fromkeys((1, 2, 3), 0)
    for item in branch.get("/shift/").json():
        hours[item["employee_id"]] += (datetime.fromisoformat(item["end_date_time"]) - datetime.fromisoformat(item["start_date_time"])).total_seconds() / 3600
    assert {person["employee_id"]: person["assigned_hours"] for person in body["employees"]} == hours
    assert hours[1] >= 6
