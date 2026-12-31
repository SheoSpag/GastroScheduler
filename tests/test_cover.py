"""Somebody does not come: who is asked, what they are told, and what happens with the shift and its hours."""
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
    actions = [entry.action for entry in db.query(AuditEntry).order_by(AuditEntry.id)]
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
    assert db.query(Lock).count() == 0
    assert kinds(team[3]) == ["cover_closed", "cover_asked"] * 2

def test_when_it_cannot_be_asked(team, branch, at):  # noqa: F811
    branch.post("/shift/", json=shift("2027-01-11"))
    assert ask(branch, 3).json() == {"error": "Publish the week first: nobody knows about this shift yet"}
    assert ask(branch, version=2).status_code == 409
    assert ask(branch, employee_ids=[1]).status_code == ask(branch, employee_ids=[99]).status_code == 404
    assert ask(branch, employee_ids=[]).status_code == 422
    at(f"{MONDAY}T12:00")  # it has started, and somebody can still come
    assert ask(branch).status_code == 201
    at(f"{MONDAY}T16:00")
    assert team[3].get("/me/covers").json() == []
    assert ask(branch, 2).json() == {"error": "That shift has already ended"}

def test_the_emails(team, branch, db, emails):  # noqa: F811
    ask(branch, employee_ids=[3])
    [asked] = [mail for mail in emails if mail["data"]["to"] == "p3@example.com"]
    assert asked["data"]["subject"] == "¿Podés cubrir un turno el 4/1?" and "Bar, el 4/1 de 10:00 a 16:00" in asked["data"]["plain"]
    assert "Employee 1" not in repr(asked)
    team[3].post("/me/covers/1/answer", json={"answer": "yes"})
    assert emails[-1]["data"]["to"] == "owner@example.com" and emails[-1]["data"]["subject"] == "Employee 3 puede cubrir el turno del 4/1"

def test_changing_the_reason_keeps_the_hours(team, branch, db):  # noqa: F811
    ask(branch)
    lock_id = db.query(Lock).one().id
    day = {"employee_id": 1, "date": MONDAY}
    done = branch.put("/branch/1/absences", json={"days": [{**day, "seen": lock_id, "absence": {"lock_reason": "vacation"}}], "seen_shifts": [1]}).json()
    db.rollback()
    assert db.query(Lock).one().missed_minutes == 360
    undone = branch.put("/branch/1/absences", json={**done["undo"], "seen_shifts": [1]}).json()
    db.rollback()
    assert (db.query(Lock).one().missed_minutes, db.query(Lock).one().lock_reason.value) == (360, "sick")
    freed = branch.put("/branch/1/absences", json={"days": [{**day, "seen": undone["undo"]["days"][0]["seen"], "absence": None}]}).json()
    branch.put("/branch/1/absences", json={**freed["undo"], "seen_shifts": [1]})
    db.rollback()
    assert db.query(Lock).one().missed_minutes == 360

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
