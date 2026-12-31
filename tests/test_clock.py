"""Marking when somebody arrives, rests and leaves: where they have to be, what is never kept, and what a manager corrects."""
from datetime import datetime, timedelta, timezone

import pytest

from app import worker
from app.crud.clock import distance
from app.models import AuditEntry, Branch, Company, Employee, Notification, TimeEntry
from app.utils import clock
from tests.conftest import add_account, client_of
from tests.test_publication import publish
from tests.test_schedule import MONDAY, branch, shift  # noqa: F401

PLACE = {"latitude": 52.520008, "longitude": 13.404954}
NEAR = {"latitude": 52.520200, "longitude": 13.405100, "accuracy": 12}  # some 24 metres away
FAR = {"latitude": 52.523000, "longitude": 13.404954, "accuracy": 12}  # some 330


class Time(datetime):
    """A clock that the test moves. It is given in the time of the branch (in January, one hour more than UTC)."""
    moment = datetime(2027, 1, 4, 9, tzinfo=timezone.utc)

    @classmethod
    def now(cls, tz=None):
        return cls.moment.astimezone(tz)

    @classmethod
    def at(cls, text):
        cls.moment = (datetime.fromisoformat(text) - timedelta(hours=1)).replace(tzinfo=timezone.utc)


@pytest.fixture
def at(monkeypatch):
    monkeypatch.setattr(clock, "datetime", Time)
    Time.at(f"{MONDAY}T09:50")
    return Time.at

@pytest.fixture
def portal(branch, db, at):  # noqa: F811
    """The employee 1, who works on Monday from 10 to 16 in a branch with the clock."""
    assert branch.put("/branch/1/clock", json={"enabled": True, **PLACE}).status_code == 200
    branch.post("/shift/", json=shift())
    publish(branch)
    return client_of(add_account(db, "ana@example.com", 1, role="employee", employee_id=1))

def time_of(client, **changes):
    return client.get("/branch/1/time", params={"from": MONDAY, "to": MONDAY, **changes}).json()


def test_a_whole_day(portal, branch, at):  # noqa: F811
    state = portal.get("/me/clock").json()
    assert (state["enabled"], state["entry"], state["shift"]["start_date_time"], state["now"]) == (True, None, f"{MONDAY}T10:00:00", f"{MONDAY}T09:50:00")

    started = portal.post("/me/clock/start", json=NEAR).json()
    assert (started["entry"]["started_at"], started["entry"]["start_proof"], started["entry"]["review"]) == (f"{MONDAY}T09:50:00", "location", "fine")
    assert portal.post("/me/clock/start", json=NEAR).json() == {"error": "You have already started working"}
    assert portal.post("/me/clock/resume").status_code == 409

    at(f"{MONDAY}T13:00")
    assert portal.post("/me/clock/break").json()["entry"]["breaks"] == [{"started_at": f"{MONDAY}T13:00:00", "ended_at": None}]
    assert portal.post("/me/clock/break").status_code == 409
    at(f"{MONDAY}T13:30")
    assert portal.post("/me/clock/resume").status_code == 200
    at(f"{MONDAY}T16:10")
    assert portal.post("/me/clock/end", json=NEAR).json()["entry"] is None

    [entry] = time_of(branch)["entries"]
    assert (entry["minutes"], entry["break_minutes"], entry["missing_break"], entry["review"], entry["end_proof"]) == (350, 30, False, "fine", "location")
    assert (entry["planned_start"], entry["planned_end"]) == (f"{MONDAY}T10:00:00", f"{MONDAY}T16:00:00")
    # They see the same, without what a manager writes for themselves
    branch.patch("/time/1", json={"version": entry["version"], "note": "Private"})
    assert portal.get("/me/time", params={"from": MONDAY, "to": MONDAY}).json() == [{key: value for key, value in entry.items() if key != "note"} | {"version": entry["version"] + 1}]
    copy = portal.get("/me/export").json()
    assert copy["worked_time"][0]["review"] == "fine" and "Private" not in repr(copy) and "approved_by_id" not in copy["worked_time"][0]
    assert "Private" in branch.get("/employee/1/export").text
    assert portal.post("/me/clock/end", json=NEAR).json() == {"error": "You have not started working"}


@pytest.mark.parametrize("position, error", [
    ({}, "Your location is needed to know that you are at the branch"),
    ({**NEAR, "accuracy": 5000}, "Your telephone does not know well enough where it is"),
    ({"latitude": NEAR["latitude"], "longitude": NEAR["longitude"]}, "Your telephone does not know well enough where it is"),
])
def test_without_knowing_where_they_are_nothing_starts(portal, db, position, error):
    assert portal.post("/me/clock/start", json=position).json() == {"error": error}
    assert db.query(TimeEntry).count() == 0

def test_far_from_the_branch(portal, branch, db):  # noqa: F811
    answer = portal.post("/me/clock/start", json=FAR)
    assert (answer.status_code, answer.json()) == (409, {"error": {"message": "You are too far from the branch", "metres": 330}})
    # Unless the branch accepts people from further away
    branch.put("/branch/1/clock", json={"enabled": True, "radius": 400, **PLACE})
    assert portal.post("/me/clock/start", json=FAR).status_code == 200
    # To leave, they have to be there too
    assert portal.post("/me/clock/end", json={**FAR, "latitude": 52.6}).status_code == 409

def test_not_knowing_well_where_they_are_helps_only_a_little(portal):
    # Some 111 metres away, and the branch accepts 50: at most 30 more
    answer = portal.post("/me/clock/start", json={"latitude": 52.521008, "longitude": PLACE["longitude"], "accuracy": 190})
    assert answer.json() == {"error": {"message": "You are too far from the branch", "metres": 110}}
    # Some 72
    assert portal.post("/me/clock/start", json={"latitude": 52.520655, "longitude": PLACE["longitude"], "accuracy": 25}).status_code == 200

def test_the_network_of_the_branch_is_enough(portal, branch):  # noqa: F811
    assert branch.put("/branch/1/clock", json={"enabled": True, "networks": ["198.51.100.4"]}).json() == {"error": "Only the network you are using now can be added"}
    mine = branch.get("/branch/1/clock").json()["your_network"]
    assert branch.put("/branch/1/clock", json={"enabled": True, "networks": [mine]}).json()["networks"] == [mine]
    assert portal.post("/me/clock/start", json={}).json()["entry"]["start_proof"] == "network"

def test_another_network(portal, branch, db):  # noqa: F811
    db.query(Branch).update({"clock_networks": ["198.51.100.4"], "latitude": None, "longitude": None})
    db.commit()
    assert portal.post("/me/clock/start", json=NEAR).json() == {"error": "You are not on the network of the branch"}

def test_a_network_that_others_have_is_not_accepted_in_production(branch, monkeypatch):  # noqa: F811
    from app.config import settings
    from app.crud import clock as crud
    monkeypatch.setattr(settings, "production", True)
    assert [crud._is_useful(address) for address in ("192.168.0.4", "10.1.2.3", "fe80::/64", "testclient", "8.8.8.8", "2a00:1450:4001::/64")] == [False, False, False, False, True, True]

def test_the_settings_need_something_to_check(branch):  # noqa: F811
    for body in ({"enabled": True}, {"enabled": True, "latitude": 52.5}, {"enabled": False, "longitude": 3}, {"enabled": True, **PLACE, "radius": 10}, {"enabled": True, "latitude": 91, "longitude": 0}):
        assert branch.put("/branch/1/clock", json=body).status_code == 422, body
    assert branch.get("/branch/1").json()["clock_enabled"] is False

def test_it_can_only_be_used_where_it_is_on(branch, db, at):  # noqa: F811
    portal = client_of(add_account(db, "ana@example.com", 1, role="employee", employee_id=1))
    assert portal.get("/me/clock").json()["enabled"] is False
    assert portal.post("/me/clock/start", json={"ask": True}).json() == {"error": "The time clock is not in use in this branch"}


def test_when_it_cannot_be_known_a_manager_decides(portal, branch, at, db):  # noqa: F811
    assert portal.post("/me/clock/start", json={"ask": True}).json()["entry"]["review"] == "pending"
    at(f"{MONDAY}T15:00")
    portal.post("/me/clock/end", json=NEAR)
    found = time_of(branch)
    assert (found["waiting"], found["entries"][0]["start_proof"], found["entries"][0]["review"]) == (1, "nothing", "pending")
    approved = branch.patch("/time/1", json={"version": found["entries"][0]["version"], "review": "fine"}).json()
    assert (approved["review"], approved["start_proof"], time_of(branch)["waiting"]) == ("fine", "nothing", 0)
    assert branch.patch("/time/1", json={"version": 1, "review": "rejected"}).status_code == 409  # it was seen before the last change
    assert db.query(Notification).filter(Notification.kind == "time_changed").count() == 0  # approving changes nothing for them
    assert branch.patch("/time/1", json={"version": approved["version"], "review": "rejected"}).json()["review"] == "rejected"
    assert db.query(Notification).filter(Notification.kind == "time_changed").count() == 1

def test_long_before_the_shift(portal, at):
    """It is not the same as having no shift, and they are told so."""
    at(f"{MONDAY}T07:00")
    state = portal.get("/me/clock").json()
    assert (state["shift"], state["is_early"]) == (None, True)
    assert portal.post("/me/clock/start", json=NEAR).json()["is_early"] is False
    at("2027-01-05T10:00")
    assert portal.get("/me/clock").json()["is_early"] is False

def test_turning_it_off_halfway(portal, branch, at):  # noqa: F811
    portal.post("/me/clock/start", json=NEAR)
    assert branch.put("/branch/1/clock", json={"enabled": False, **PLACE}).status_code == 200
    assert portal.get("/auth/me").json()["clock_enabled"] is True  # the buttons have to be there to leave
    assert portal.post("/me/clock/end", json=NEAR).status_code == 200
    assert portal.get("/auth/me").json()["clock_enabled"] is False

def test_without_a_shift_it_also_has_to_be_approved(portal, at):
    at("2027-01-05T10:00")
    entry = portal.post("/me/clock/start", json=NEAR).json()["entry"]
    assert (entry["review"], entry["planned_start"], entry["date"]) == ("pending", None, "2027-01-05")

def test_a_shift_after_midnight_is_of_the_day_it_started(portal, branch, at):  # noqa: F811
    branch.patch("/area/1", json={"closing_time": "03:00:00"})
    branch.patch("/shift/1", json={"start_date_time": f"{MONDAY}T19:00:00", "end_date_time": "2027-01-05T02:00:00"})
    assert publish(branch, accept_issues=True).status_code == 201
    at("2027-01-05T00:10")  # they arrive very late
    assert portal.post("/me/clock/start", json=NEAR).json()["entry"]["date"] == MONDAY


def test_whoever_forgets_to_leave(portal, branch, at):  # noqa: F811
    portal.post("/me/clock/start", json=NEAR)
    at(f"{MONDAY}T15:00")
    portal.post("/me/clock/break")
    at("2027-01-05T09:50")
    assert portal.get("/me/clock").json()["entry"] is None
    assert portal.post("/me/clock/end", json=NEAR).json() == {"error": "You have not started working"}
    [entry] = time_of(branch)["entries"]
    assert (entry["is_running"], entry["ended_at"], entry["minutes"], entry["review"], entry["breaks"]) == (False, None, None, "pending", [])
    # Nobody can approve it without saying when they left
    assert branch.patch("/time/1", json={"version": entry["version"], "review": "fine"}).json() == {"error": "Say first when that person left"}
    fixed = branch.patch("/time/1", json={"version": entry["version"], "ended_at": f"{MONDAY}T16:00:00"}).json()
    assert (fixed["minutes"], fixed["review"], fixed["start_proof"], fixed["end_proof"], fixed["missing_break"]) == (370, "fine", "location", "manager", True)

def test_the_worker_closes_what_was_forgotten(portal, branch, at):  # noqa: F811
    portal.post("/me/clock/start", json=NEAR)
    worker.clean()
    assert time_of(branch)["entries"][0]["is_running"] is True
    at("2027-01-05T09:50")
    worker.clean()
    assert (time_of(branch)["entries"][0]["is_running"], time_of(branch)["waiting"]) == (False, 1)


def test_a_manager_writes_and_corrects_hours(portal, branch, at, db):  # noqa: F811
    at(f"{MONDAY}T20:00")
    def create(start, end, **data):
        return branch.post("/branch/1/time", json={"employee_id": 1, "started_at": f"{MONDAY}T{start}", "ended_at": f"{MONDAY}T{end}", **data})
    breaks = [{"started_at": f"{MONDAY}T12:00:00", "ended_at": f"{MONDAY}T12:30:00"}]
    created = create("10:00:00", "16:30:00", breaks=breaks, note="Sin celular").json()
    assert (created["minutes"], created["review"], created["start_proof"], created["planned_end"]) == (360, "fine", "manager", f"{MONDAY}T16:00:00")
    assert create("15:00:00", "17:00:00").json() == {"error": "That person already has hours saved at that time"}
    for start, end in (("18:00:00", "17:00:00"), ("18:00:00", "18:00:00"), ("19:00:00", "21:00:00")):
        assert create(start, end).status_code == 422
    assert create("17:00:00", "18:00:00", breaks=breaks).json() == {"error": "Breaks must be inside the time worked, one after another"}
    assert create("17:00:00", "18:00:00").status_code == 201

    changed = branch.patch("/time/1", json={"version": 1, "ended_at": f"{MONDAY}T16:00:00", "breaks": []}).json()
    assert (changed["minutes"], changed["breaks"], changed["note"], changed["version"]) == (360, [], "Sin celular", 2)
    [change] = db.query(AuditEntry).filter(AuditEntry.action == "time.updated")
    assert (change.data["before"]["end"], change.data["after"]["end"]) == (f"{MONDAY}T16:30", f"{MONDAY}T16:00")
    assert "celular" not in repr(change.data)

def test_a_note_decides_nothing(portal, branch, at, db):  # noqa: F811
    portal.post("/me/clock/start", json={"ask": True})
    at(f"{MONDAY}T15:00")
    portal.post("/me/clock/end", json=NEAR)
    def change(**data):
        return branch.patch("/time/1", json={"version": time_of(branch)["entries"][0]["version"], **data}).json()
    told = lambda: db.query(Notification).filter(Notification.kind == "time_changed").count()  # noqa: E731
    assert change(note="Lo llamo")["review"] == "pending" and db.query(TimeEntry).one().approved_at is None
    assert (change(review="rejected")["review"], told()) == ("rejected", 1)
    assert (change(note="No vino")["review"], told()) == ("rejected", 1)
    assert (change(review="fine")["review"], told()) == ("fine", 2)  # it counts again, and they are told

def test_correcting_the_day(portal, branch, at):  # noqa: F811
    at("2027-01-05T20:00")
    created = branch.post("/branch/1/time", json={"employee_id": 1, "started_at": "2027-01-05T10:00:00", "ended_at": "2027-01-05T16:00:00"}).json()
    assert (created["date"], created["planned_start"]) == ("2027-01-05", None)
    moved = branch.patch("/time/1", json={"version": 1, "started_at": f"{MONDAY}T10:00:00", "ended_at": f"{MONDAY}T16:00:00"}).json()
    assert (moved["date"], moved["planned_start"], moved["planned_end"]) == (MONDAY, f"{MONDAY}T10:00:00", f"{MONDAY}T16:00:00")
    back = branch.patch("/time/1", json={"version": 2, "started_at": "2027-01-05T10:00:00", "ended_at": "2027-01-05T16:00:00"}).json()
    assert (back["date"], back["planned_start"]) == ("2027-01-05", None)

def test_nobody_is_twice_at_work(portal, branch, at):  # noqa: F811
    at(f"{MONDAY}T12:00")
    branch.post("/branch/1/time", json={"employee_id": 1, "started_at": f"{MONDAY}T08:00:00", "ended_at": f"{MONDAY}T12:04:00"})
    portal.post("/me/clock/start", json=NEAR)
    entry = time_of(branch)["entries"][1]
    # Not even while the other one goes on
    assert branch.patch("/time/2", json={"version": entry["version"], "started_at": f"{MONDAY}T11:00:00"}).json() == {"error": "That person already has hours saved at that time"}
    at(f"{MONDAY}T16:00")
    assert portal.post("/me/clock/end", json=NEAR).json()["has_to_be_approved"] is True  # four minutes are twice

@pytest.mark.parametrize("started, ended, waits", [("09:50", "18:59", False), ("09:50", "19:10", True), ("15:00", "18:59", False)])
def test_leaving_much_later_has_to_be_approved(portal, branch, at, started, ended, waits):  # noqa: F811
    """They probably forgot. The hours are kept, and a manager looks at them."""
    at(f"{MONDAY}T{started}")
    portal.post("/me/clock/start", json=NEAR)
    at(f"{MONDAY}T{ended}")
    assert portal.post("/me/clock/end", json=NEAR).json()["has_to_be_approved"] is waits
    assert time_of(branch)["waiting"] == waits

def test_short_stops_are_not_a_break(portal, branch, at):  # noqa: F811
    at(f"{MONDAY}T20:00")
    breaks = [{"started_at": f"{MONDAY}T{hour}:00:00", "ended_at": f"{MONDAY}T{hour}:10:00"} for hour in (11, 12, 13)]
    entry = branch.post("/branch/1/time", json={"employee_id": 1, "started_at": f"{MONDAY}T10:00:00", "ended_at": f"{MONDAY}T17:00:00", "breaks": breaks}).json()
    assert (entry["break_minutes"], entry["minutes"], entry["missing_break"]) == (30, 390, True)
    breaks = [{"started_at": f"{MONDAY}T{hour}:00:00", "ended_at": f"{MONDAY}T{hour}:15:00"} for hour in (11, 13)]
    assert branch.patch("/time/1", json={"version": 1, "breaks": breaks}).json()["missing_break"] is False

def test_no_more_than_fifty_breaks(portal, branch, at):  # noqa: F811
    """Otherwise nobody could correct that day any more."""
    portal.post("/me/clock/start", json=NEAR)
    for _ in range(50):
        assert (portal.post("/me/clock/break").status_code, portal.post("/me/clock/resume").status_code) == (200, 200)
    assert portal.post("/me/clock/break").json() == {"error": "There are too many breaks in this day"}
    entry = time_of(branch)["entries"][0]
    assert branch.patch("/time/1", json={"version": entry["version"], "breaks": entry["breaks"]}).status_code == 200

def test_a_break_that_was_the_leave(portal, branch, at):  # noqa: F811
    portal.post("/me/clock/start", json=NEAR)
    at(f"{MONDAY}T14:00")
    entry = portal.post("/me/clock/break").json()["entry"]
    at(f"{MONDAY}T18:00")
    fixed = branch.patch(f"/time/{entry['id']}", json={"version": entry["version"], "ended_at": f"{MONDAY}T14:00:00"})
    assert (fixed.status_code, fixed.json()["breaks"], fixed.json()["minutes"]) == (200, [], 250)

def test_after_leaving_nobody_asks_whether_they_have_arrived(portal, branch, at):  # noqa: F811
    assert portal.get("/me/clock").json()["last"] is None
    portal.post("/me/clock/start", json=NEAR)
    at(f"{MONDAY}T15:50")
    left = portal.post("/me/clock/end", json=NEAR).json()
    assert left["shift"] and left["last"] == {"started_at": f"{MONDAY}T09:50:00", "ended_at": f"{MONDAY}T15:50:00"}
    at(f"{MONDAY}T20:00")
    assert portal.get("/me/clock").json()["last"]
    at(f"{MONDAY}T23:59")
    assert portal.get("/me/clock").json()["last"]
    at("2027-01-05T06:00")
    assert portal.get("/me/clock").json()["last"] is None

def test_nobody_starts_a_hundred_times(portal, at):
    for _ in range(20):
        assert portal.post("/me/clock/start", json={"ask": True}).status_code == 200
        assert portal.post("/me/clock/end", json={"ask": True}).status_code == 200
    assert portal.post("/me/clock/start", json={"ask": True}).json() == {"error": "You have already started many times today"}

def test_whoever_changes_branch_halfway_can_leave(portal, branch, db):  # noqa: F811
    portal.post("/me/clock/start", json=NEAR)
    branch.post("/branch/", json={"address": "Street 2", "company_id": 1})
    db.query(Employee).filter(Employee.id == 1).update({"branch_id": 2})
    db.commit()
    state = portal.get("/me/clock").json()
    assert (state["by_location"], state["entry"]["id"]) == (True, 1)
    assert portal.post("/me/clock/end", json=NEAR).status_code == 200
    assert portal.get("/me/clock").json()["enabled"] is False

def test_deleting_somebody_forgets_their_hours(portal, branch, db, at):  # noqa: F811
    at(f"{MONDAY}T20:00")
    branch.post("/branch/1/time", json={"employee_id": 1, "started_at": f"{MONDAY}T10:00:00", "ended_at": f"{MONDAY}T16:00:00"})
    branch.post("/branch/1/time", json={"employee_id": 2, "started_at": f"{MONDAY}T10:00:00", "ended_at": f"{MONDAY}T16:00:00"})
    assert branch.delete("/employee/1").status_code == 200
    db.rollback()
    left = {(entry.action, entry.entity_id): entry.data for entry in db.query(AuditEntry)}
    assert left["time.created", 1] == {} and left["time.created", 2]["after"]["start"] and left["employee.erased", 1]["branch_id"] == 1

def test_the_night_when_the_clocks_change(branch, at):  # noqa: F811
    at("2027-03-29T12:00")
    # From 22 to 6 there are seven hours: at 2 it was already 3
    entry = branch.post("/branch/1/time", json={"employee_id": 1, "started_at": "2027-03-27T22:00:00", "ended_at": "2027-03-28T06:00:00"}).json()
    assert (entry["minutes"], entry["started_at"], entry["ended_at"]) == (420, "2027-03-27T22:00:00", "2027-03-28T06:00:00")


def test_where_they_were_is_never_kept(portal, branch, db, caplog, at):  # noqa: F811
    with caplog.at_level("DEBUG"):
        portal.post("/me/clock/start", json=NEAR)
        portal.post("/me/clock/end", json=FAR)
        portal.post("/me/clock/end", json={**NEAR, "latitude": "52.52x"})
    everything = repr([
        [{column.key: getattr(row, column.key) for column in model.__table__.columns} for row in db.query(model)] for model in (TimeEntry, AuditEntry, Notification)
    ]) + caplog.text + repr(portal.get("/me/export").json())
    assert not any(place in everything for place in ("52.52", "13.40", "testclient"))

def test_the_law_says_how_long_hours_are_kept(portal, branch, db, at):  # noqa: F811
    portal.post("/me/clock/start", json=NEAR)
    at(f"{MONDAY}T16:00")
    portal.post("/me/clock/end", json=NEAR)
    db.query(Company).update({"retention_months": 6})
    db.commit()
    at("2028-06-01T12:00")
    worker.clean()
    assert db.query(TimeEntry).count() == 1
    at("2029-02-01T12:00")
    worker.clean()
    assert db.query(TimeEntry).count() == 0

def test_it_goes_on_without_a_subscription(portal, branch, db, at):  # noqa: F811
    """The hours have to be kept even if nobody pays for the application."""
    db.query(Company).update({"subscription": "canceled", "paid_until": datetime(2026, 1, 1)})
    db.commit()
    assert portal.post("/me/clock/start", json=NEAR).status_code == 200
    assert portal.post("/me/clock/break").status_code == 200
    assert portal.post("/me/clock/end", json=NEAR).status_code == 200
    [entry] = time_of(branch)["entries"]
    assert branch.patch("/time/1", json={"version": entry["version"], "review": "fine"}).status_code == 200
    assert branch.patch("/shift/1", json={"end_date_time": f"{MONDAY}T15:00:00"}).status_code == 403

def test_somebody_who_left(portal, db):
    db.query(Employee).filter(Employee.id == 1).update({"is_active": False})
    db.commit()
    assert portal.post("/me/clock/start", json=NEAR).status_code == 409

def test_only_what_is_open(portal, branch, at, db):  # noqa: F811
    portal.post("/me/clock/start", json={"ask": True})
    seen = lambda: [(item["id"], item["review"], item["is_running"]) for item in time_of(branch, open_only=True)["entries"]]
    at(f"{MONDAY}T15:00")
    portal.post("/me/clock/end", json=NEAR)
    assert seen() == [(1, "pending", False)]
    entry = time_of(branch)["entries"][0]
    branch.patch("/time/1", json={"version": entry["version"], "review": "fine"})
    assert seen() == [] and len(time_of(branch)["entries"]) == 1
    portal.post("/me/clock/start", json=NEAR)
    assert seen() == [(2, "fine", True)]
    branch.post("/lock/", json={"employee_id": 2, "locked_date": MONDAY, "lock_reason": "sick"})
    assert time_of(branch, open_only=True)["missed"] == []


def test_distance():
    assert distance(52.520008, 13.404954, 52.520008, 13.404954) == 0
    assert 340_000 < distance(48.8566, 2.3522, 51.5074, -0.1278) < 346_000  # Paris and London
    assert 218 < distance(0, 179.999, 0, -179.999) < 226  # on both sides of the line of the date
