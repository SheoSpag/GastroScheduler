"""Somebody does not come: who is asked, what they are told, and what happens with the shift and its hours."""
from datetime import date, datetime

import pytest

from app import worker
from app.models import AuditEntry, Lock, PublishedShift, ScheduleVersion
from tests.conftest import add_account, client_of
from tests.test_clock import at  # noqa: F401
from tests.test_publication import WEEK, publish, shifts_of
from tests.test_schedule import MONDAY, branch, shift  # noqa: F401

TUESDAY = "2027-01-05"


@pytest.fixture
def team(branch, db, at):  # noqa: F811
    """Four people of the bar. On Monday the 1 works, and also the 2; the 3 and the 4 are free. The 4 has no access."""
    branch.post("/employee/", json={"name": "Employee 4", "hourly_wage": 10.0, "monthly_hours": 10, "branch_id": 1})
    branch.post("/employee/4/role/1")
    branch.post("/shift/", json=shift())
    branch.post("/shift/", json=shift(employee_id=2))
    publish(branch)
    return {number: client_of(add_account(db, f"p{number}@example.com", 1, role="employee", employee_id=number)) for number in (1, 2, 3)}

def ask(client, shift_id=1, **data):
    return client.post(f"/shift/{shift_id}/cover", json={"version": 1, "is_sick": True, "employee_ids": [3, 4], **data})

def kinds(portal):
    return [item["kind"] for item in portal.get("/me/notifications").json()]


def test_who_can_cover(team, branch):  # noqa: F811
    branch.post("/employee/", json={"name": "Minor", "hourly_wage": 10.0, "monthly_hours": 40, "branch_id": 1, "is_minor": True})
    branch.post("/employee/5/role/1")
    branch.post("/employee/", json={"name": "Cook", "hourly_wage": 10.0, "monthly_hours": 40, "branch_id": 1})  # of nothing here
    found = branch.get("/shift/1/cover").json()
    assert found["is_published"] and found["request"] is None
    shift = found["shift"]
    assert (shift["id"], shift["version"], shift["date"], shift["employee_name"], shift["start_date_time"][11:16]) == (1, 1, MONDAY, "Employee 1", "10:00")
    assert [(item["name"], item["can_be_told"], item["warning"]) for item in found["candidates"]] == [
        ("Employee 3", True, None), ("Employee 4", False, "The employee works more than their contract"),
    ]
    assert [(item["name"], item["detail"]) for item in found["others"]] == [
        ("Employee 2", "The employee already has a shift for that day"), ("Minor", "They are under 18"),
    ]

def test_from_the_call_to_the_shift(team, branch, db):  # noqa: F811
    request = ask(branch).json()
    assert (request["status"], request["absent_name"], [item["was_told"] for item in request["answers"]]) == ("open", "Employee 1", [True, False])
    # Whoever is missing is ill that day, with the hours that they were going to work
    [lock] = db.query(Lock)
    assert (lock.employee_id, lock.locked_date.isoformat(), lock.lock_reason.value, lock.missed_minutes) == (1, MONDAY, "sick", 360)

    # Nobody is told who it is, nor why
    [asked] = team[3].get("/me/covers").json()
    assert (asked["status"], asked["area"], asked["start_date_time"], asked["answer"]) == ("open", "Bar", f"{MONDAY}T10:00:00", None)
    assert kinds(team[3]) == ["cover_asked"] and kinds(team[2]) == []
    written = repr(asked) + repr(team[3].get("/me/notifications").json()) + repr(team[3].get("/me/export").json()["cover_answers"])
    assert not any(word in written for word in ("Employee 1", "absent", "sick"))

    assert team[2].post("/me/covers/1/answer", json={"answer": "yes"}).status_code == 404  # nobody asked them
    assert team[3].post("/me/covers/1/answer", json={"answer": "yes"}).json()["answer"] == "yes"
    [seen] = branch.get("/branch/1/covers").json()
    assert [(item["name"], item["answer"]) for item in seen["answers"]] == [("Employee 3", "yes"), ("Employee 4", None)]

    confirmed = branch.post("/cover/1/confirm", json={"employee_id": 3}).json()
    assert (confirmed["status"], confirmed["covered_by_name"], confirmed["shift_id"]) == ("filled", "Employee 3", 1)
    saved = branch.get("/shift/1").json()
    assert (saved["employee_id"], saved["is_pinned"], saved["version"]) == (3, True, 2)
    # It is seen at once, without publishing the week again
    assert [item["date"] for item in shifts_of(team[3])] == [MONDAY] and shifts_of(team[1]) == []
    assert [item["status"] for item in team[3].get("/me/covers").json()] == ["confirmed"]
    assert kinds(team[3]) == ["cover_confirmed", "cover_asked"] and kinds(team[1]) == ["schedule_changed"]
    # The hours are of whoever covered, and the other keeps theirs as missed
    missed = branch.get("/branch/1/time", params={"from": MONDAY, "to": MONDAY}).json()["missed"]
    assert missed == [{"employee_id": 1, "date": MONDAY, "minutes": 360, "lock_reason": "sick"}]
    assert team[1].get("/me/absences", params={"from": MONDAY, "to": MONDAY}).json()[0]["missed_minutes"] == 360
    assert branch.post("/cover/1/confirm", json={"employee_id": 4}).json() == {"error": "This shift no longer needs to be covered"}
    actions = [entry.action for entry in db.query(AuditEntry).order_by(AuditEntry.id) if entry.action != "employee.exported"]
    assert actions[-5:] == ["absence.created", "cover.asked", "cover.answered", "shift.updated", "cover.confirmed"]
    assert "sick" not in repr([entry.data for entry in db.query(AuditEntry)])

def test_only_that_shift_is_published(team, branch, db):  # noqa: F811
    """Whatever else the manager was preparing stays as it was: nobody has seen it."""
    branch.patch("/shift/2", json={"end_date_time": f"{MONDAY}T17:00:00"})
    branch.post("/shift/", json=shift(TUESDAY, employee_id=2))
    ask(branch)
    assert branch.post("/cover/1/confirm", json={"employee_id": 4}).status_code == 200  # they said it on the telephone
    [seen] = shifts_of(team[2])
    assert seen["end_date_time"] == f"{MONDAY}T16:00:00"
    week = branch.get(WEEK).json()
    assert [(item["employee_id"], item["kind"]) for item in week["changes"]] == [(2, "changed"), (2, "added")]
    assert (week["published"]["number"], week["published"]["changes"]) == (2, {"added": 1, "changed": 0, "removed": 1})
    # The first version is still what it was
    assert {item.employee_id for item in db.query(PublishedShift).join(ScheduleVersion).filter(ScheduleVersion.number == 1)} == {1, 2}
    assert db.query(ScheduleVersion).filter(ScheduleVersion.is_current).count() == 1

def test_the_others_are_told_that_it_is_over(team, branch, db):  # noqa: F811
    branch.delete("/shift/2")
    ask(branch, employee_ids=[2, 3, 4])
    team[2].post("/me/covers/1/answer", json={"answer": "yes"})
    team[3].post("/me/covers/1/answer", json={"answer": "no"})
    branch.post("/cover/1/confirm", json={"employee_id": 4})
    assert kinds(team[2])[0] == "cover_closed"
    assert "cover_closed" not in kinds(team[3])  # they had said no
    assert [item["status"] for item in team[2].get("/me/covers").json()] == ["closed"] and team[3].get("/me/covers").json() == []

def test_confirming_checks_the_rules_again(team, branch):  # noqa: F811
    ask(branch)
    team[3].post("/me/covers/1/answer", json={"answer": "yes"})
    branch.post("/shift/", json=shift(employee_id=3, start="10:00:00", end="14:00:00"))
    assert branch.post("/cover/1/confirm", json={"employee_id": 3}).json() == {"error": "The employee already has a shift for that day"}
    assert branch.post("/cover/1/confirm", json={"employee_id": 1}).json() == {"error": "It is the person who is missing"}
    assert branch.get("/shift/1").json()["employee_id"] == 1

@pytest.mark.parametrize("change", [
    lambda client: client.delete("/shift/1"),
    lambda client: client.patch("/shift/1", json={"employee_id": 4}),
    lambda client: client.post("/branch/1/schedule/generate", json={"week_start": MONDAY, "replace_existing": True}),
])
def test_if_the_shift_changes_nobody_is_needed(team, branch, change):  # noqa: F811
    ask(branch)
    assert change(branch).is_success
    assert team[3].get("/me/covers").json() == []
    assert team[3].post("/me/covers/1/answer", json={"answer": "yes"}).status_code == 409
    assert branch.post("/cover/1/confirm", json={"employee_id": 3}).status_code == 409
    assert branch.get("/branch/1/covers").json()[0]["status"] == "cancelled"
    worker.clean()
    assert kinds(team[3])[0] == "cover_closed"

def test_looking_for_nobody_any_more(team, branch, db):  # noqa: F811
    ask(branch)
    assert ask(branch).json() == {"error": "Someone else has just changed this. Reload and try again"}
    assert branch.post("/cover/1/cancel", json={}).json()["status"] == "cancelled"
    assert db.query(Lock).count() == 1  # they are still ill
    again = ask(branch).json()
    assert branch.post(f"/cover/{again['id']}/cancel", json={"comes_after_all": True}).status_code == 200
    db.rollback()
    assert db.query(Lock).count() == 0  # it was blocked by the first one, not before
    assert kinds(team[3]) == ["cover_closed", "cover_asked"] * 2

def test_when_it_cannot_be_asked(team, branch, at):  # noqa: F811
    branch.post("/shift/", json=shift("2027-01-11"))
    assert ask(branch, 3).json() == {"error": "Publish the week first: nobody knows about this shift yet"}
    assert ask(branch, version=2).status_code == 409
    assert ask(branch, employee_ids=[1]).status_code == ask(branch, employee_ids=[99]).status_code == 404
    at(f"{MONDAY}T12:00")  # it has started, and somebody can still come
    assert ask(branch).status_code == 201
    at(f"{MONDAY}T16:00")
    assert team[3].get("/me/covers").json() == []
    assert ask(branch, 2).json() == {"error": "That shift has already ended"}

def test_with_nobody_to_ask_it_is_only_noted(team, branch, db):  # noqa: F811
    answer = ask(branch, employee_ids=[])
    assert (answer.status_code, answer.json()) == (201, None)
    [lock] = db.query(Lock)
    assert (lock.lock_reason.value, lock.missed_minutes) == ("sick", 360)
    assert branch.get("/branch/1/covers").json() == [] and branch.get("/shift/1/cover").json()["request"] is None
    assert ask(branch).status_code == 201  # somebody can still be asked later

def test_who_cannot_be_asked(team, branch):  # noqa: F811
    branch.post("/employee/", json={"name": "Minor", "hourly_wage": 10.0, "monthly_hours": 40, "branch_id": 1, "is_minor": True})
    assert ask(branch, employee_ids=[5]).json() == {"error": "They are under 18"}

@pytest.mark.parametrize("is_sick", [True, False])
def test_coming_after_all_leaves_the_day_as_it_was(team, branch, db, is_sick):  # noqa: F811
    branch.put("/branch/1/absences", json={"days": [{"employee_id": 1, "date": MONDAY, "absence": {"lock_reason": "vacation", "note": "Playa"}}], "seen_shifts": [1]})
    for _ in range(2):  # also when it is asked, forgotten and asked again
        request = ask(branch, is_sick=is_sick).json()
        db.rollback()
        assert (db.query(Lock).one().lock_reason.value, db.query(Lock).one().missed_minutes) == ("sick" if is_sick else "vacation", 360)
        branch.post(f"/cover/{request['id']}/cancel", json={})
    request = ask(branch, is_sick=is_sick).json()
    branch.post(f"/cover/{request['id']}/cancel", json={"comes_after_all": True})
    db.rollback()
    lock = db.query(Lock).one()
    assert (lock.lock_reason.value, lock.note, lock.missed_minutes, lock.reason_before) == ("vacation", "Playa", None, None)

def test_for_another_reason_it_is_not_a_day_that_they_asked_for(team, branch, db):  # noqa: F811
    ask(branch, is_sick=False)
    assert db.query(Lock).one().lock_reason is None
    assert team[1].get("/me/absences", params={"from": MONDAY, "to": MONDAY}).json()[0]["lock_reason"] is None

def test_an_illness_keeps_the_hours_that_were_published(team, branch, db):  # noqa: F811
    def sick(day, employee_id=1, **data):
        branch.put("/branch/1/absences", json={"days": [{"employee_id": employee_id, "date": day, "absence": {"lock_reason": "sick"}}], "seen_shifts": [1, 2], **data})
        db.rollback()
        return db.query(Lock).filter(Lock.employee_id == employee_id).order_by(Lock.id.desc()).first().missed_minutes
    assert sick(MONDAY) == 360 and sick(TUESDAY) is None
    assert branch.post("/lock/", json={"employee_id": 2, "locked_date": MONDAY, "lock_reason": "sick"}).json()["missed_minutes"] == 360
    assert branch.patch("/lock/3", json={"locked_date": TUESDAY}).json()["missed_minutes"] is None
    # Of a holiday nothing is noted. When it becomes an illness, it is
    branch.post("/lock/", json={"employee_id": 3, "locked_date": MONDAY, "lock_reason": "vacation"})
    assert branch.get("/lock/4").json()["missed_minutes"] is None
    assert branch.patch("/lock/4", json={"lock_reason": "sick"}).json()["missed_minutes"] is None  # they were not going to work
    branch.delete("/lock/3")
    branch.post("/lock/", json={"employee_id": 2, "locked_date": MONDAY, "lock_reason": "vacation"})
    assert branch.patch("/lock/5", json={"lock_reason": "sick"}).json()["missed_minutes"] == 360

def test_the_manager_is_told_once(team, branch, db, emails):  # noqa: F811
    ask(branch, employee_ids=[3])
    for answer in ("no", "yes", "no", "yes"):
        team[3].post("/me/covers/1/answer", json={"answer": answer})
    assert len([mail for mail in emails if mail["data"]["to"] == "owner@example.com"]) == 1

def test_whoever_asked_and_plans_elsewhere_is_not_told(team, branch, db, emails):  # noqa: F811
    branch.post("/branch/", json={"address": "Street 2", "company_id": 1})
    manager = add_account(db, "m@example.com", 1, role="manager", branch_id=1)
    assert ask(client_of(manager), employee_ids=[3]).status_code == 201
    manager.branch_id = 2
    db.commit()
    team[3].post("/me/covers/1/answer", json={"answer": "yes"})
    assert not any(mail["data"]["to"] == "m@example.com" for mail in emails)

def test_the_copy_of_whoever_was_missing_and_of_who_covered(team, branch, db):  # noqa: F811
    ask(branch)
    branch.post("/cover/1/confirm", json={"employee_id": 3})
    absent, covered = (team[number].get("/me/export").json() for number in (1, 3))
    assert [(item["date"], item["area"], item["status"]) for item in absent["shifts_not_worked"]] == [(MONDAY, "Bar", "filled")] and absent["shifts_covered"] == []
    assert [item["area"] for item in covered["shifts_covered"]] == ["Bar"] and "Employee 1" not in repr(covered)
    db.rollback()
    assert db.query(AuditEntry).filter(AuditEntry.action == "employee.exported").count() == 2

def test_the_emails(team, branch, db, emails):  # noqa: F811
    ask(branch, employee_ids=[3])
    [asked] = [mail for mail in emails if mail["data"]["to"] == "p3@example.com"]
    assert asked["data"]["subject"] == "¿Podés cubrir un turno el 4/1?" and "Bar, el 4/1 de 10:00 a 16:00" in asked["data"]["plain"]
    assert "Employee 1" not in repr(asked)
    team[3].post("/me/covers/1/answer", json={"answer": "yes"})
    assert emails[-1]["data"]["to"] == "owner@example.com" and emails[-1]["data"]["subject"] == "Employee 3 puede cubrir el turno del 4/1"

def test_correcting_the_reason_and_undoing_it(team, branch, db):  # noqa: F811
    ask(branch)
    lock_id = db.query(Lock).one().id
    day = {"employee_id": 1, "date": MONDAY}
    done = branch.put("/branch/1/absences", json={"days": [{**day, "seen": lock_id, "absence": {"lock_reason": "vacation"}}], "seen_shifts": [1]}).json()
    db.rollback()
    assert db.query(Lock).one().missed_minutes is None  # they were not ill, nor missed anything
    undone = branch.put("/branch/1/absences", json={**done["undo"], "seen_shifts": [1]}).json()
    db.rollback()
    assert (db.query(Lock).one().missed_minutes, db.query(Lock).one().lock_reason.value) == (360, "sick")
    freed = branch.put("/branch/1/absences", json={"days": [{**day, "seen": undone["undo"]["days"][0]["seen"], "absence": None}]}).json()
    branch.put("/branch/1/absences", json={**freed["undo"], "seen_shifts": [1]})
    db.rollback()
    assert db.query(Lock).one().missed_minutes == 360

def test_undoing_an_illness_leaves_the_holiday(team, branch, db):  # noqa: F811
    day = {"employee_id": 1, "date": MONDAY}
    holiday = branch.put("/branch/1/absences", json={"days": [{**day, "absence": {"lock_reason": "vacation"}}], "seen_shifts": [1]}).json()["undo"]["days"][0]["seen"]
    done = branch.put("/branch/1/absences", json={"days": [{**day, "seen": holiday, "absence": {"lock_reason": "sick"}}], "seen_shifts": [1]}).json()
    db.rollback()
    assert (db.query(Lock).one().missed_minutes, db.query(Lock).one().reason_before.value) == (360, "vacation")
    branch.put("/branch/1/absences", json={**done["undo"], "seen_shifts": [1]})
    db.rollback()
    lock = db.query(Lock).one()
    assert (lock.lock_reason.value, lock.missed_minutes, lock.reason_before) == ("vacation", None, None)

@pytest.mark.parametrize("how", ["calendar", "day"])
def test_an_illness_noted_elsewhere_also_remembers_the_holiday(team, branch, db, how):  # noqa: F811
    day = {"employee_id": 1, "date": MONDAY}
    lock_id = branch.post("/lock/", json={"employee_id": 1, "locked_date": MONDAY, "lock_reason": "vacation"}).json()["id"]
    if how == "day":
        branch.patch(f"/lock/{lock_id}", json={"lock_reason": "sick"})
    else:
        branch.put("/branch/1/absences", json={"days": [{**day, "seen": lock_id, "absence": {"lock_reason": "sick"}}], "seen_shifts": [1]})
    ask(branch)
    branch.post("/cover/1/cancel", json={"comes_after_all": True})
    db.rollback()
    lock = db.query(Lock).one()
    assert (lock.lock_reason.value, lock.missed_minutes, lock.reason_before) == ("vacation", None, None)

def test_withdrawing_a_holiday_keeps_the_illness(team, branch, db, at):  # noqa: F811
    at("2026-12-30T10:00")
    request = team[1].post("/me/requests", json={"kind": "vacation", "first_date": MONDAY, "last_date": TUESDAY}).json()
    assert branch.post(f"/request/{request['id']}/approve", json={}).status_code == 200
    ask(branch)
    assert branch.post(f"/request/{request['id']}/reject", json={}).status_code == 200
    db.rollback()
    [lock] = db.query(Lock)
    assert (lock.locked_date.isoformat(), lock.lock_reason.value, lock.missed_minutes, lock.request_id) == (MONDAY, "sick", 360, None)

def test_the_hours_are_the_published_ones(team, branch, db):  # noqa: F811
    branch.patch("/shift/1", json={"end_date_time": f"{MONDAY}T14:00:00"})  # nobody has been told
    ask(branch, version=2)
    db.rollback()
    assert db.query(Lock).one().missed_minutes == 360

@pytest.mark.parametrize("marked", ["rejected", "fine"])
def test_whoever_goes_home_ill_missed_only_the_rest(team, branch, db, at, marked):  # noqa: F811
    at(f"{MONDAY}T14:30")
    entry = branch.post("/branch/1/time", json={"employee_id": 1, "started_at": f"{MONDAY}T10:00:00", "ended_at": f"{MONDAY}T14:15:00", "breaks": [{"started_at": f"{MONDAY}T12:00:00", "ended_at": f"{MONDAY}T12:15:00"}]}).json()
    branch.patch(f"/time/{entry['id']}", json={"version": entry["version"], "review": marked})
    ask(branch)
    left = 360 if marked == "rejected" else 120
    seen = branch.get("/branch/1/time", params={"from": MONDAY, "to": MONDAY}).json()
    assert [item["minutes"] for item in seen["missed"]] == [left]
    assert team[1].get("/me/absences", params={"from": MONDAY, "to": MONDAY}).json()[0]["missed_minutes"] == left
    assert team[1].get("/me/export").json()["absences"][0]["missed_minutes"] == left

@pytest.mark.parametrize("how", ["reason", "freed"])
def test_an_illness_noted_again_finds_the_hours_that_somebody_covers(team, branch, db, how):  # noqa: F811
    ask(branch)
    branch.post("/cover/1/confirm", json={"employee_id": 3})
    number = db.query(Lock).one().id
    # A note with the same date is not moving it
    assert branch.patch(f"/lock/{number}", json={"locked_date": MONDAY, "note": "Certificate"}).json()["missed_minutes"] == 360
    if how == "reason":
        assert branch.patch(f"/lock/{number}", json={"lock_reason": "vacation"}).json()["missed_minutes"] is None
        assert branch.patch(f"/lock/{number}", json={"lock_reason": "sick"}).json()["missed_minutes"] == 360
    else:
        branch.delete(f"/lock/{number}")
        assert branch.post("/lock/", json={"employee_id": 1, "locked_date": MONDAY, "lock_reason": "sick"}).json()["missed_minutes"] == 360

def test_a_covered_shift_that_was_taken_out_later_is_not_missed(team, branch, db):  # noqa: F811
    ask(branch)  # the 2 has another one with the same hours
    assert branch.post("/cover/1/confirm", json={"employee_id": 3}).status_code == 200
    branch.delete(f"/lock/{db.query(Lock).one().id}")
    db.rollback()
    noted = lambda: branch.post("/lock/", json={"employee_id": 1, "locked_date": MONDAY, "lock_reason": "sick"}).json()
    branch.delete("/shift/1")
    first = noted()
    assert first["missed_minutes"] == 360  # it is still what was published
    branch.delete(f"/lock/{first['id']}")
    assert publish(branch, accept_issues=True).status_code == 201
    assert noted()["missed_minutes"] is None

@pytest.mark.parametrize("what", ["hours", "names", "deleted"])
def test_what_happens_to_whoever_covers_does_not_take_the_hours_of_the_ill(team, branch, db, what):  # noqa: F811
    branch.delete("/shift/2")  # nobody else has those hours
    assert publish(branch, accept_issues=True).status_code == 201
    ask(branch)
    assert branch.post("/cover/1/confirm", json={"employee_id": 3}).status_code == 200
    if what == "hours":
        assert branch.patch("/shift/1", json={"end_date_time": f"{MONDAY}T15:00:00"}).status_code == 200
    elif what == "names":
        assert branch.patch("/area/1", json={"name": "Terrace"}).status_code == 200
        branch.patch("/shift/1", json={"end_date_time": f"{MONDAY}T15:30:00"})
    else:
        assert branch.delete("/employee/3").status_code == 200
    if what != "deleted":  # there is nothing new to tell
        assert publish(branch, accept_issues=True).status_code == 201
    number = db.query(Lock).filter(Lock.employee_id == 1).one().id
    db.rollback()
    branch.patch(f"/lock/{number}", json={"lock_reason": "vacation"})
    assert branch.patch(f"/lock/{number}", json={"lock_reason": "sick"}).json()["missed_minutes"] == 360

def test_a_night_that_somebody_covers_is_counted_once(team, branch, db, at):  # noqa: F811
    branch.patch("/area/1", json={"closing_time": "06:00:00"})
    branch.patch("/shift/1", json={"start_date_time": f"{MONDAY}T21:00:00", "end_date_time": f"{TUESDAY}T05:00:00"})
    assert publish(branch, accept_issues=True).status_code == 201
    at(f"{TUESDAY}T03:00")
    entry = branch.post("/branch/1/time", json={"employee_id": 1, "started_at": f"{MONDAY}T21:00:00", "ended_at": f"{TUESDAY}T02:00:00"}).json()
    assert ask(branch, version=branch.get("/shift/1").json()["version"]).status_code == 201
    assert branch.post("/cover/1/confirm", json={"employee_id": 3}).status_code == 200
    seen = lambda: branch.get("/branch/1/time", params={"from": MONDAY, "to": TUESDAY}).json()
    assert [item["minutes"] for item in seen()["missed"]] == [480 - 300]
    # Correcting them after midnight, or writing them again, leaves them in the shift that they had
    branch.patch(f"/time/{entry['id']}", json={"version": entry["version"], "started_at": f"{TUESDAY}T00:10:00"})
    assert [(item["date"], item["minutes"], item["planned_start"]) for item in seen()["entries"]] == [(MONDAY, 110, f"{MONDAY}T21:00:00")]
    assert [item["minutes"] for item in seen()["missed"]] == [480 - 110]
    branch.patch(f"/time/{entry['id']}", json={"version": entry["version"] + 1, "review": "rejected"})
    branch.post("/branch/1/time", json={"employee_id": 1, "started_at": f"{TUESDAY}T00:10:00", "ended_at": f"{TUESDAY}T02:00:00"})
    assert [item["minutes"] for item in seen()["missed"]] == [480 - 110]

def test_an_illness_of_a_night_when_the_clocks_change(team, branch, db, at):  # noqa: F811
    at("2027-03-20T10:00")
    db.query(Lock).delete()
    version = ScheduleVersion(branch_id=1, week_start=date(2027, 3, 22), number=1, is_current=True, changes={}, shifts=[PublishedShift(
        start_date_time=datetime(2027, 3, 27, 22), end_date_time=datetime(2027, 3, 28, 6), date=date(2027, 3, 27), break_minutes=30, area_name="Bar", role_name="", role_id=1, employee_id=1,
    )])
    db.add(version)
    db.commit()
    noted = branch.post("/lock/", json={"employee_id": 1, "locked_date": "2027-03-27", "lock_reason": "sick"}).json()
    assert noted["missed_minutes"] == 420  # at 2 it is already 3

@pytest.mark.parametrize("comes", ["before", "after"])
def test_a_holiday_that_is_withdrawn_does_not_come_back(team, branch, db, at, comes):  # noqa: F811
    at("2026-12-30T10:00")
    request = team[1].post("/me/requests", json={"kind": "vacation", "first_date": MONDAY, "last_date": MONDAY}).json()["id"]
    branch.post(f"/request/{request}/approve", json={})
    branch.put("/branch/1/absences", json={"days": [{"employee_id": 1, "date": MONDAY, "seen": db.query(Lock).one().id, "absence": {"lock_reason": "sick"}}], "seen_shifts": [1]})
    for step in ("comes", "withdrawn") if comes == "before" else ("withdrawn", "comes"):
        assert (branch.delete("/shift/1/cover") if step == "comes" else branch.post(f"/request/{request}/reject", json={})).status_code == 200
    db.rollback()
    assert db.query(Lock).count() == 0

def test_not_coming_on_a_holiday(team, branch, db, at):  # noqa: F811
    """The shift was still theirs, but they were not going to work it."""
    at("2026-12-30T10:00")
    request = team[1].post("/me/requests", json={"kind": "vacation", "first_date": MONDAY, "last_date": MONDAY}).json()["id"]
    branch.post(f"/request/{request}/approve", json={})
    ask(branch, is_sick=False)
    own = lambda: [(item["lock_reason"], item["missed_minutes"]) for item in team[1].get("/me/absences", params={"from": MONDAY, "to": MONDAY}).json()]
    assert own() == [("vacation", None)]
    branch.post(f"/request/{request}/reject", json={})  # it is not a holiday any more, and they do not come
    assert own() == [(None, 360)]

@pytest.mark.parametrize("how", ["calendar", "day"])
def test_freeing_the_day_ends_the_search(team, branch, db, how):  # noqa: F811
    ask(branch)
    lock_id = db.query(Lock).one().id
    if how == "day":
        branch.delete(f"/lock/{lock_id}")
    else:
        branch.put("/branch/1/absences", json={"days": [{"employee_id": 1, "date": MONDAY, "seen": lock_id, "absence": None}]})
    assert branch.post("/cover/1/confirm", json={"employee_id": 3}).status_code == 409
    assert kinds(team[3]) == ["cover_closed", "cover_asked"]

def test_coming_after_all_when_nobody_was_asked(team, branch, db):  # noqa: F811
    assert branch.get("/shift/1/cover").json()["noted"] is None
    assert branch.delete("/shift/1/cover").status_code == 409
    ask(branch, employee_ids=[], is_sick=False)
    assert branch.get("/shift/1/cover").json()["noted"] == "other"
    assert branch.delete("/shift/1/cover").json()["noted"] is None
    assert db.query(Lock).count() == 0
    ask(branch)
    assert branch.get("/shift/1/cover").json()["noted"] == "sick"
    assert branch.delete("/shift/1/cover").json()["request"] is None and kinds(team[3])[0] == "cover_closed"

def test_the_activity_does_not_say_who_is_ill(team, branch, db):  # noqa: F811
    said = []
    for is_sick in (True, False):
        branch.post("/lock/", json={"employee_id": 1, "locked_date": MONDAY, "lock_reason": "vacation"})
        first = db.query(AuditEntry).count()
        ask(branch, is_sick=is_sick, employee_ids=[])
        db.rollback()
        said.append([entry.action for entry in db.query(AuditEntry).order_by(AuditEntry.id).offset(first)])
        branch.delete(f"/lock/{db.query(Lock).one().id}")
    assert said[0] == said[1] == ["absence.updated"]

@pytest.mark.parametrize("what", ["/employee/1", "/branch/1"])
def test_nothing_is_left_of_whoever_is_deleted(team, branch, db, what):  # noqa: F811
    ask(branch)
    team[3].post("/me/covers/1/answer", json={"answer": "yes"})
    branch.post("/cover/1/confirm", json={"employee_id": 3})
    assert branch.delete(what).status_code == 200
    db.rollback()
    left = [(entry.action, entry.data) for entry in db.query(AuditEntry) if entry.action.startswith(("shift.", "cover.", "absence."))]
    gone = {1} if "employee" in what else {1, 2, 3}
    named = {part.get("employee_id") for _, data in left for part in (data, data.get("before") or {}, data.get("after") or {})}
    assert not named & gone and (what == "/branch/1" or 2 in named)
    assert all(data == {} for action, data in left if action.startswith("absence."))

def test_the_bell_has_everything_that_waits(team, branch):  # noqa: F811
    news = lambda monday: branch.get("/branch/1/news", params={"week_start": monday})  # noqa: E731
    assert news(TUESDAY).status_code == 422
    assert news(MONDAY).json() == {"requests": [], "published": [MONDAY], "covers": [], "hours_waiting": 0}
    assert news("2026-12-28").json()["published"] == [MONDAY] and news("2027-01-11").json()["published"] == []
    ask(branch)
    team[3].post("/me/covers/1/answer", json={"answer": "yes"})
    team[3].post("/me/requests", json={"kind": "vacation", "first_date": "2027-02-01", "last_date": "2027-02-02"})
    waiting = news(MONDAY).json()
    assert [item["employee"]["name"] for item in waiting["requests"]] == ["Employee 3"]
    assert [item["answers"][0]["answer"] for item in waiting["covers"]] == ["yes"]
