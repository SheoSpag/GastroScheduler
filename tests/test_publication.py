"""Rules of each company, peaks, pinned shifts, publishing and requests: what a week goes through."""
from datetime import date, datetime, timedelta

import pytest

from app.models import Company, Employee, Lock, Notification, Shift
from app.utils.shift_rules import MINUTES_PER_DAY as DAY, RULES
from services.scheduler import AreaDemand, Worker, solve_week
from tests.conftest import client_of, add_account
from tests.test_schedule import MONDAY, URL, branch, shift  # noqa: F401

WEEK = f"/branch/1/schedule/{MONDAY}"
H = 60


@pytest.fixture
def employee(branch, db):  # noqa: F811
    """The portal of the employee 1."""
    return client_of(add_account(db, "ana@example.com", 1, role="employee", employee_id=1))

def publish(client, week=WEEK, **data):
    return client.post(f"{week}/publish", json={"revision": client.get(week).json()["revision"], **data})

def shifts_of(portal):
    return portal.get("/me/shifts", params={"from": MONDAY, "to": "2027-01-10"}).json()

def details(week, level):
    return [issue["detail"] for issue in week["issues"] if issue["level"] == level]


def test_employees_only_see_what_is_published(branch, employee):  # noqa: F811
    week = branch.get(WEEK).json()
    assert (week["published"], week["changes"], week["shifts"]) == (None, [], 0)
    assert publish(branch).json() == {"error": "There is nothing new to publish"}

    branch.post("/shift/", json=shift())
    branch.post("/shift/", json=shift(employee_id=2))
    assert shifts_of(employee) == []
    assert [change["kind"] for change in branch.get(WEEK).json()["changes"]] == ["added", "added"]

    published = publish(branch).json()
    assert (published["version"]["number"], published["affected"], published["notified"]) == (1, 2, 1)
    [seen] = shifts_of(employee)
    assert (seen["start_date_time"], seen["area"], seen["role"], seen["branch"]) == (f"{MONDAY}T10:00:00", "Bar", "Bartender", "Fake Street 123")
    assert employee.get("/me/weeks", params={"from": MONDAY, "to": MONDAY}).json()[0]["week_start"] == MONDAY

    # What is changed afterwards is not seen until it is published again
    branch.patch("/shift/1", json={"end_date_time": f"{MONDAY}T18:00:00"})
    branch.delete("/shift/2")
    assert shifts_of(employee) == [seen]
    [mine, other] = branch.get(WEEK).json()["changes"]
    assert (mine["kind"], mine["before"]["end_date_time"], mine["after"]["end_date_time"]) == ("changed", f"{MONDAY}T16:00:00", f"{MONDAY}T18:00:00")
    assert (other["kind"], other["name"], other["after"]) == ("removed", "Employee 2", None)

    assert publish(branch).json()["version"]["changes"] == {"added": 0, "changed": 1, "removed": 1}
    assert (shifts_of(employee)[0]["end_date_time"], shifts_of(employee)[0]["break_minutes"]) == (f"{MONDAY}T18:00:00", 30)
    assert [n["kind"] for n in employee.get("/me/notifications").json()] == ["schedule_changed", "schedule_published"]
    assert publish(branch).status_code == 409

    # The first version is still as it was
    versions = branch.get(f"{WEEK}/versions").json()
    assert [(v["number"], v["is_current"], v["published_by"]["email"]) for v in versions] == [(2, True, "owner@example.com"), (1, False, "owner@example.com")]
    first = branch.get(f"/version/{versions[1]['id']}").json()
    assert [s["end_date_time"] for s in first["shifts"]] == [f"{MONDAY}T16:00:00"] * 2


@pytest.mark.parametrize("change", [
    lambda c: c.post("/shift/", json=shift(employee_id=2)), lambda c: c.patch("/shift/1", json={"end_date_time": f"{MONDAY}T17:00"}),
    lambda c: c.delete("/shift/1"), lambda c: c.delete("/role/1"), lambda c: c.delete("/area/1"), lambda c: c.delete("/employee/1"),
    lambda c: c.post(URL, json={"week_start": MONDAY, "replace_existing": True}),
])
def test_only_what_was_reviewed_is_published(branch, change):  # noqa: F811
    branch.post("/shift/", json=shift())
    reviewed = branch.get(WEEK).json()["revision"]
    assert change(branch).is_success
    response = branch.post(f"{WEEK}/publish", json={"revision": reviewed})
    assert (response.status_code, response.json()) == (409, {"error": "The week changed after you reviewed it. Review it again"})
    assert branch.get(f"{WEEK}/versions").json() == []


def test_a_shift_that_breaks_a_rule_needs_confirmation(branch, employee):  # noqa: F811
    branch.post("/shift/", json=shift())
    branch.post("/lock/", json={"locked_date": MONDAY, "employee_id": 1, "lock_reason": "sick"})
    week = branch.get(WEEK).json()
    assert details(week, "error") == ["The employee has that day blocked"]
    assert publish(branch).status_code == 409
    assert shifts_of(employee) == []
    assert publish(branch, accept_issues=True).status_code == 201


def test_warnings(branch, db):  # noqa: F811
    db.get(Company, 1).time_zone = "Europe/Berlin"
    db.commit()
    # In March 2027 the clocks change on the night of Saturday 27
    branch.patch("/area/1", json={"opening_time": "00:00", "closing_time": "00:00"})
    branch.patch("/employee/1", json={"monthly_hours": 20})
    for day in ("2027-03-22", "2027-03-23"):
        branch.post("/shift/", json=shift(day=day))
    branch.post("/shift/", json={**shift(day="2027-03-27", start="22:00"), "end_date_time": "2027-03-28T04:00:00", "employee_id": 2})
    week = branch.get("/branch/1/schedule/2027-03-22").json()
    assert details(week, "error") == []
    assert set(details(week, "warning")) == {
        "The employee works more than their contract", "There is less staff than the minimum",
        "The clocks change during the shift: it is one hour longer or shorter",
    }
    gaps = [issue for issue in week["issues"] if issue["area"]]
    assert (gaps[0]["start"], gaps[0]["end"], gaps[0]["count"]) == ("2027-03-22T00:00:00", "2027-03-22T10:00:00", 1)
    assert publish(branch, "/branch/1/schedule/2027-03-22").status_code == 201  # they do not stop anyone


def test_the_rest_of_the_night_the_clocks_change(branch, db):  # noqa: F811
    """From 20:00 to 7:00 there are eleven hours on the clock, but only ten pass."""
    db.get(Company, 1).time_zone = "Europe/Berlin"
    db.commit()
    branch.patch("/area/1", json={"opening_time": "00:00", "closing_time": "00:00"})
    branch.post("/shift/", json=shift(day="2027-03-27", start="14:00:00", end="20:00:00"))
    branch.post("/shift/", json=shift(day="2027-03-28", start="07:00:00", end="12:00:00"))
    branch.post("/shift/", json=shift(day="2027-03-27", start="14:00:00", end="19:00:00", employee_id=2))
    branch.post("/shift/", json=shift(day="2027-03-28", start="07:00:00", end="12:00:00", employee_id=2))
    [issue] = [issue for issue in branch.get("/branch/1/schedule/2027-03-22").json()["issues"] if "clocks" in issue["detail"]]
    assert (issue["level"], issue["employee_id"], issue["start"]) == ("warning", 1, "2027-03-28T07:00:00")
    assert issue["detail"] == "The clocks change before the shift: the rest is one hour shorter than it seems"


def test_an_error_that_appears_after_the_review(branch):  # noqa: F811
    """Nobody accepts what they have not seen: the shifts are the same, but one is now on a blocked day."""
    branch.post("/shift/", json=shift())
    seen = branch.get(WEEK).json()["revision"]
    branch.post("/lock/", json={"locked_date": MONDAY, "employee_id": 1})
    response = branch.post(f"{WEEK}/publish", json={"revision": seen, "accept_issues": True})
    assert (response.status_code, response.json()) == (409, {"error": "The week changed after you reviewed it. Review it again"})
    assert publish(branch, accept_issues=True).status_code == 201


def test_breaks_of_minors(branch, employee):  # noqa: F811
    """German JArbSchG, section 11: more than for an adult."""
    branch.patch("/employee/1", json={"is_minor": True})
    for day, end in (("2027-01-04", "14:30:00"), ("2027-01-05", "15:00:00"), ("2027-01-06", "16:00:00"), ("2027-01-07", "17:00:00")):
        assert branch.post("/shift/", json=shift(day=day, end=end)).status_code == 201
    branch.post("/shift/", json=shift(employee_id=2, end="17:00:00"))
    publish(branch)
    assert [seen["break_minutes"] for seen in shifts_of(employee)] == [0, 30, 30, 60]
    saved = branch.get("/version/1").json()["shifts"]
    assert [row["break_minutes"] for row in saved if row["employee_id"] == 2] == [30]


def test_the_past_does_not_need_whoever_left(branch):  # noqa: F811
    """The shifts someone worked are neither an error nor lost when that person is not there any more."""
    past = "/branch/1/schedule/2025-01-06"
    branch.post("/shift/", json=shift(day="2025-01-06"))
    branch.post("/shift/", json=shift(day="2025-01-06", employee_id=2))
    publish(branch, past)
    assert branch.patch("/employee/1", json={"is_active": False}).status_code == 200
    assert details(branch.get(past).json(), "error") == []
    branch.delete("/shift/2")
    assert branch.post(f"{past}/restore").json() == {"left_out": 0}
    assert branch.get(past).json()["changes"] == []


def test_what_ended_today_is_also_a_record(branch, monkeypatch):  # noqa: F811
    """Someone works from 10 to 16 and leaves at 18: that shift is as good as those of yesterday."""
    from app.crud import employee, publication, shift as shifts
    moment = datetime(2027, 1, 4, 12)
    for module, name in ((employee, "now"), (publication, "local_now"), (shifts, "now")):
        monkeypatch.setattr(module, name, lambda company: moment)
    branch.post("/shift/", json=shift())
    publish(branch)
    leave = {"is_active": False}
    assert branch.patch("/employee/1", json=leave).status_code == 409
    moment = datetime(2027, 1, 4, 18)
    assert branch.patch("/employee/1", json=leave).status_code == 200
    assert details(branch.get(WEEK).json(), "error") == []
    assert branch.post(f"{WEEK}/restore").json() == {"left_out": 0}
    # Their hours can still be corrected, but not moved to what has not happened yet
    [saved] = branch.get(f"/branch/1/shifts?from={MONDAY}&to={MONDAY}").json()
    def change(end):
        return branch.patch(f"/shift/{saved['id']}", json={"start_date_time": saved["start_date_time"], "end_date_time": end}).status_code
    assert change("2027-01-04T15:30:00") == 200
    assert change("2027-01-04T18:30:00") == 409


def test_an_error_does_not_hide_another_one(branch):  # noqa: F811
    branch.post("/shift/", json=shift())
    branch.patch("/employee/1", json={"is_minor": True})
    branch.patch("/company/1/settings", json={"min_shift_minutes": 60, "max_shift_minutes": 300})
    seen = branch.get(WEEK).json()
    assert details(seen, "error") == ["A shift cannot be longer than 5 hours"]
    branch.post("/lock/", json={"locked_date": MONDAY, "employee_id": 1})
    assert branch.post(f"{WEEK}/publish", json={"revision": seen["revision"], "accept_issues": True}).status_code == 409
    assert set(details(branch.get(WEEK).json(), "error")) == {"A shift cannot be longer than 5 hours", "The employee has that day blocked"}


def test_a_different_break_is_published(branch, employee):  # noqa: F811
    """The employee has to know it, although the times are the same."""
    past = "/branch/1/schedule/2025-01-06"
    branch.post("/shift/", json=shift(day="2025-01-06", end="17:00:00"))
    branch.post("/shift/", json=shift(end="17:00:00"))
    publish(branch, past)
    publish(branch)
    seen = branch.get(WEEK).json()["revision"]
    branch.patch("/employee/1", json={"is_minor": True})
    week = branch.get(WEEK).json()
    assert week["revision"] != seen
    [change] = week["changes"]
    assert (change["kind"], change["before"]["break_minutes"], change["after"]["break_minutes"]) == ("changed", 30, 60)
    publish(branch)
    assert [row["break_minutes"] for row in shifts_of(employee) if row["date"] == MONDAY] == [60]
    # That day it was the one of an adult, also if something else of that week is published now
    assert branch.get(past).json()["changes"] == []
    branch.post("/shift/", json=shift(day="2025-01-07", employee_id=2))
    version = publish(branch, past).json()["version"]
    assert version["changes"] == {"added": 1, "changed": 0, "removed": 0}
    saved = branch.get(f"/version/{version['id']}").json()
    assert [row["break_minutes"] for row in saved["shifts"] if row["employee_id"] == 1] == [30] and len(saved["changes"]) == 1


def test_unpaid_breaks_do_not_count_for_the_contract(branch):  # noqa: F811
    branch.patch("/company/1/settings", json={"breaks_paid": False})
    for number in (1, 2, 3):
        branch.patch(f"/employee/{number}", json={"monthly_hours": 130})  # 30 hours a week
    body = branch.post(URL, json={"week_start": MONDAY}).json()
    for person in body["employees"]:
        lengths = [
            (datetime.fromisoformat(s["end_date_time"]) - datetime.fromisoformat(s["start_date_time"])).total_seconds() / H
            for s in body["shifts"] if s["employee_id"] == person["employee_id"]
        ]
        worked = sum(minutes - (30 if minutes > 6 * H else 0) for minutes in lengths) / H
        assert person["assigned_hours"] == pytest.approx(worked, abs=0.05)
        assert worked <= person["contracted_hours"]
    assert "The employee works more than their contract" not in details(branch.get(WEEK).json(), "warning")


def test_short_notice(branch):  # noqa: F811
    tomorrow = date.today() + timedelta(days=1)
    monday = (tomorrow - timedelta(days=tomorrow.weekday())).isoformat()
    branch.post("/shift/", json=shift(day=tomorrow.isoformat()))
    text = "Some shifts change with less notice than you set"
    assert text in details(branch.get(f"/branch/1/schedule/{monday}").json(), "warning")
    branch.patch("/company/1/settings", json={"notice_days": 0})
    assert text not in details(branch.get(f"/branch/1/schedule/{monday}").json(), "warning")


def test_restoring_what_was_published(branch):  # noqa: F811
    assert branch.post(f"{WEEK}/restore").status_code == 409
    branch.post("/shift/", json=shift(is_pinned=True))
    branch.post("/shift/", json=shift(employee_id=2))
    publish(branch)
    branch.patch("/shift/1", json={"end_date_time": f"{MONDAY}T18:00:00"})
    branch.delete("/employee/2/role/1")
    branch.delete("/shift/2")
    branch.delete("/employee/2/role/1")
    branch.post("/shift/", json=shift(employee_id=3))

    assert branch.post(f"{WEEK}/restore").json() == {"left_out": 1}  # the employee 2 no longer has that job
    [restored] = branch.get("/branch/1/shifts", params={"from": MONDAY, "to": MONDAY}).json()
    assert (restored["employee_id"], restored["end_date_time"], restored["is_pinned"]) == (1, f"{MONDAY}T16:00:00", True)
    assert [change["kind"] for change in branch.get(WEEK).json()["changes"]] == ["removed"]


def test_the_past_is_corrected_in_silence(branch, employee, db):  # noqa: F811
    branch.post("/shift/", json=shift(day="2025-01-06"))
    assert publish(branch, "/branch/1/schedule/2025-01-06").json()["affected"] == 0
    assert db.query(Notification).count() == 0


def test_someone_with_published_shifts_cannot_disappear(branch):  # noqa: F811
    branch.post("/branch/", json={"address": "Street 2", "company_id": 1})
    branch.post("/shift/", json=shift())
    publish(branch)
    branch.delete("/shift/1")
    for data in ({"is_active": False}, {"branch_id": 2}):
        response = branch.patch("/employee/1", json=data)
        assert (response.status_code, response.json()) == (409, {"error": "The employee still has published shifts. Remove them and publish the week first"})
    publish(branch)
    assert branch.patch("/employee/1", json={"branch_id": 2}).status_code == 200


def test_two_people_editing_the_same_shift(branch):  # noqa: F811
    seen = branch.post("/shift/", json=shift()).json()["version"]
    assert branch.patch("/shift/1", json={"end_date_time": f"{MONDAY}T17:00", "version": seen}).json()["version"] == seen + 1
    response = branch.patch("/shift/1", json={"end_date_time": f"{MONDAY}T18:00", "version": seen})
    assert (response.status_code, response.json()) == (409, {"error": "Someone else has just changed this shift. Reload and try again"})


def test_the_planner_respects_pinned_shifts(branch):  # noqa: F811
    pinned = branch.post("/shift/", json=shift(is_pinned=True, start="12:00:00")).json()
    branch.post("/shift/", json=shift(day="2027-01-05"))
    assert branch.post(URL, json={"week_start": MONDAY}).status_code == 409
    assert branch.post(URL, json={"week_start": MONDAY, "replace_existing": True}).status_code == 201
    saved = branch.get("/branch/1/shifts", params={"from": MONDAY, "to": "2027-01-10"}).json()
    assert pinned in saved
    monday = [s for s in saved if s["date"] == MONDAY]
    assert [s for s in monday if s["employee_id"] == 1] == [pinned]
    # From 10 to 12 and from 16 to 18 someone else is there
    assert any(s["start_date_time"].endswith("10:00:00") for s in monday) and any(s["end_date_time"].endswith("18:00:00") for s in monday)
    # With only pinned shifts there is nothing to replace
    for row in saved:
        if row != pinned:
            branch.delete(f"/shift/{row['id']}")
    assert branch.post(URL, json={"week_start": MONDAY}).status_code == 201


def test_minors_are_left_to_a_person(branch):  # noqa: F811
    branch.patch("/employee/1", json={"is_minor": True})
    for number in (2, 3):
        branch.patch(f"/employee/{number}", json={"monthly_hours": 174})
    body = branch.post(URL, json={"week_start": MONDAY}).json()
    assert 1 not in {s["employee_id"] for s in body["shifts"]}
    branch.patch("/area/1", json={"closing_time": "02:00"})
    monday = "2027-02-01"
    assert branch.post("/shift/", json=shift(day=monday, start="18:00:00", end="23:00:00")).json() == {"error": "Someone under 18 can only work between 6:00 and 22:00"}
    assert branch.post("/shift/", json=shift(day=monday, start="16:00:00", end="22:00:00")).status_code == 201


def test_rules_of_each_company(branch, other_company):  # noqa: F811
    def shift_of(hours):
        return branch.post("/shift/", json=shift(end=f"{10 + hours}:00:00"))
    branch.patch("/area/1", json={"closing_time": "23:00"})
    assert shift_of(9).json() == {"error": "A shift cannot be longer than 8 hours"}
    rules = branch.patch("/company/1/settings", json={"max_shift_minutes": 570, "min_rest_minutes": 720}).json()
    assert (rules["max_shift_minutes"], rules["min_rest_minutes"]) == (570, 720)
    assert shift_of(9).status_code == 201
    assert branch.post("/shift/", json=shift(day="2027-01-05", start="10:00:00", end="19:00:00")).status_code == 201
    assert other_company.get("/company/2/settings").json()["max_shift_minutes"] == 480
    for wrong in ({"max_shift_minutes": 660}, {"min_rest_minutes": 600}, {"max_days_per_week": 7}, {"min_shift_minutes": 600}, {"currency": "XXX"}):
        assert branch.patch("/company/1/settings", json=wrong).status_code == 422, wrong

    # The planner uses them too
    branch.patch("/company/1/settings", json={"max_shift_minutes": 300})
    body = branch.post(URL, json={"week_start": "2027-02-01"})
    assert body.status_code == 422 or all(
        datetime.fromisoformat(s["end_date_time"]) - datetime.fromisoformat(s["start_date_time"]) <= timedelta(hours=5) for s in body.json()["shifts"]
    )


def staff_at(assignments, moment):
    return sum(a.start <= moment < a.end for a in assignments)

def test_the_planner_covers_the_peaks():
    # From 10 to 22 with one person; on Friday from 19 to 22 three, and on Tuesday from 10 to 12 nobody is needed
    friday, tuesday = 4 * DAY, DAY
    area = AreaDemand(1, 1, 3, [(day * DAY + 10 * H, day * DAY + 22 * H) for day in range(7)], peaks=[
        (friday + 19 * H, friday + 22 * H, 3), (tuesday + 10 * H, tuesday + 12 * H, 0),
    ])
    workers = [Worker(number, 30 * H, {1}) for number in range(1, 6)]
    solution = solve_week([area], workers, RULES)
    assert solution.status in ("optimal", "feasible")
    for minute in range(friday + 19 * H, friday + 22 * H, 30):
        assert staff_at(solution.assignments, minute) == 3
    for day in range(7):
        for minute in range(day * DAY + (12 if day == 1 else 10) * H, day * DAY + 22 * H, 30):
            assert 1 <= staff_at(solution.assignments, minute) <= 3

    # With two people the peak is impossible, and only the peak
    solution = solve_week([area], [Worker(1, 48 * H, {1}), Worker(2, 48 * H, {1})], RULES)
    assert solution.status == "infeasible"
    assert {(gap.start, gap.end) for gap in solution.gaps if gap.missing_staff} >= {(friday + 19 * H, friday + 22 * H)}


def test_peaks_of_an_area(branch):  # noqa: F811
    def put(**values):
        return branch.put("/area/1/peaks", json={"peaks": [{"week_day": 4, "start_time": "14:00", "end_time": "18:00", "minimum_staff": 2, **values}]})
    assert put().json()["peaks"] == [{"week_day": 4, "start_time": "14:00:00", "end_time": "18:00:00", "minimum_staff": 2}]
    for wrong in ({"minimum_staff": 3}, {"end_time": "14:00"}, {"start_time": "14:10"}, {"week_day": 7}):
        assert put(**wrong).status_code == 422, wrong
    assert branch.patch("/area/1", json={"maximum_staff": 1}).status_code == 422
    shifts = branch.post(URL, json={"week_start": MONDAY}).json()["shifts"]
    friday = [s for s in shifts if s["date"] == "2027-01-08"]
    for hour in range(14, 18):
        moment = f"2027-01-08T{hour}:00:00"
        assert sum(s["start_date_time"] <= moment < s["end_date_time"] for s in friday) == 2
    assert not [issue for issue in branch.get(WEEK).json()["issues"] if issue["area"]]
    assert branch.put("/area/1/peaks", json={"peaks": []}).json()["peaks"] == []


def test_a_peak_after_midnight_on_sunday(branch):  # noqa: F811
    """The one of Sunday night goes on during the first hours of Monday, also of this Monday."""
    from app.crud.schedule import _build_peaks
    from app.models import Area, AreaPeak
    from datetime import time
    area = Area(peaks=[AreaPeak(week_day=6, start_time=time(22), end_time=time(2), minimum_staff=2)])
    assert _build_peaks(area) == [(6 * DAY + 22 * H, 7 * DAY + 2 * H, 2), (-2 * H, 2 * H, 2)]
    # The other way round: what early Monday needs also counts for the Sunday that closes after midnight.
    area = Area(peaks=[AreaPeak(week_day=0, start_time=time(0), end_time=time(2), minimum_staff=3)])
    assert _build_peaks(area) == [(0, 2 * H, 3), (7 * DAY, 7 * DAY + 2 * H, 3)]


def test_a_request(branch, employee, db, emails):  # noqa: F811
    first = date.today() + timedelta(days=30)
    def ask(start=0, end=2, **values):
        body = {"kind": "vacation", "first_date": (first + timedelta(days=start)).isoformat(), "last_date": (first + timedelta(days=end)).isoformat(), "note": "A trip"}
        return employee.post("/me/requests", json={**body, **values})

    assert ask(start=-40).status_code == 422
    assert ask(end=-1).status_code == 422
    assert ask(end=60).status_code == 422
    assert ask(kind="sick").status_code == 422
    assert ask().status_code == 201
    assert ask(start=2, end=4).json() == {"error": "There is already a request for some of those days"}

    [waiting] = branch.get("/branch/1/requests", params={"status": "pending"}).json()
    assert (waiting["employee"], waiting["note"]) == ({"id": 1, "name": "Employee 1"}, "A trip")
    branch.post("/lock/", json={"locked_date": first.isoformat(), "employee_id": 1})  # one day was already blocked
    branch.post("/shift/", json=shift(day=(first + timedelta(days=1)).isoformat()))

    answered = branch.post("/request/1/approve", json={"answer": "Enjoy"}).json()
    assert [s["date"] for s in answered["shifts"]] == [(first + timedelta(days=1)).isoformat()]
    assert db.query(Lock).count() == 3
    assert branch.post("/request/1/approve", json={}).status_code == 409
    [own] = employee.get("/me/requests").json()
    assert (own["status"], own["answer"]) == ("approved", "Enjoy")
    assert employee.post("/me/requests/1/cancel").status_code == 409
    assert emails[-1]["data"]["to"] == "ana@example.com" and "Enjoy" not in emails[-1]["data"]["plain"]
    absences = employee.get("/me/absences", params={"from": first.isoformat(), "to": (first + timedelta(days=5)).isoformat()}).json()
    assert [absence["lock_reason"] for absence in absences] == ["wish", "vacation", "vacation"]

    # Someone with the page open since it was pending does not undo the approval without knowing
    assert branch.post("/request/1/reject", json={"seen": "pending"}).status_code == 409

    # Withdrawing it frees only the days that it had blocked
    assert branch.post("/request/1/reject", json={"seen": "approved"}).status_code == 200
    db.expire_all()
    assert [lock.locked_date for lock in db.query(Lock)] == [first]
    assert ask(start=0, end=0).status_code == 201
    assert employee.post("/me/requests/2/cancel").json()["status"] == "cancelled"
    assert branch.post("/request/2/approve", json={}).status_code == 409


def test_announcements(branch, employee, emails):  # noqa: F811
    yesterday = (date.today() - timedelta(days=2)).isoformat()
    branch.post("/branch/1/announcements", json={"title": "Old", "body": "x", "expires_on": yesterday})
    created = branch.post("/branch/1/announcements", json={"title": "Closed on Monday", "body": "Works in the kitchen\nSee you"})
    assert created.status_code == 201
    assert [row["title"] for row in employee.get("/me/announcements").json()] == ["Closed on Monday"]
    assert "Closed on Monday" in emails[-1]["data"]["plain"]
    assert employee.patch("/me/preferences", json={"email_notifications": False}).json()["email_notifications"] is False
    sent = len(emails)
    branch.post("/branch/1/announcements", json={"title": "Another", "body": "x"})
    assert len(emails) == sent
    assert employee.get("/me/notifications").json()[0]["read_at"] is None
    employee.post("/me/notifications/read")
    assert all(row["read_at"] for row in employee.get("/me/notifications").json())


def test_deleting_an_area_does_not_change_the_history(branch, employee, db):  # noqa: F811
    branch.post("/shift/", json=shift())
    publish(branch)
    assert branch.delete("/area/1").status_code == 200
    assert db.query(Shift).count() == 0
    assert shifts_of(employee)[0]["area"] == "Bar"
    assert db.get(Employee, 1)


def test_announcements_have_a_limit(branch):  # noqa: F811
    """Each one is an email for everyone."""
    codes = [branch.post("/branch/1/announcements", json={"title": "x", "body": "x"}).status_code for _ in range(21)]
    assert codes == [201] * 20 + [429]


def test_what_employees_download_about_themselves(branch, employee):  # noqa: F811
    """Neither the shifts that nobody has published nor what a manager wrote for the other managers."""
    branch.post("/shift/", json=shift())
    publish(branch)
    branch.post("/shift/", json=shift(day="2027-01-05"))
    branch.post("/lock/", json={"locked_date": "2027-01-06", "employee_id": 1, "note": "Written for the managers"})
    own = employee.get("/me/export")
    assert "Written for" not in own.text and "shifts" not in own.json() and len(own.json()["published_shifts"]) == 1
    assert [absence["locked_date"] for absence in own.json()["absences"]] == ["2027-01-06"]
    complete = branch.get("/employee/1/export")
    assert "Written for" in complete.text and len(complete.json()["shifts"]) == 2
