from datetime import date, timedelta

import pytest

from app.models import Lock
from tests.test_schedule import MONDAY, branch, shift  # noqa: F401

URL = "/branch/1/absences"
MONTH = [str(date(2027, 1, 1) + timedelta(days=number)) for number in range(31)]
CHANGED = {"error": "Someone else has just changed this. Reload and try again"}


def days(people, dates, absence, seen=None):
    return [{"employee_id": person, "date": day, "seen": (seen or {}).get((person, day)), "absence": absence} for person in people for day in dates]

def state(db):
    """What there is, without the numbers, which are new each time."""
    db.rollback()
    return sorted((lock.employee_id, str(lock.locked_date), lock.lock_reason and lock.lock_reason.value, lock.note, lock.request_id) for lock in db.query(Lock))

def ids(client):
    response = client.get("/lock/?limit=500")
    return {(lock["employee_id"], lock["locked_date"]): lock["id"] for lock in (response.json() if response.status_code == 200 else [])}


def test_a_rectangle_of_days_and_people(branch, db):  # noqa: F811
    response = branch.put(URL, json={"days": days((1, 2, 3), MONTH, {"lock_reason": "vacation", "note": "Beach"})})
    assert response.status_code == 200, response.json()
    assert state(db) == [(person, day, "vacation", "Beach", None) for person in (1, 2, 3) for day in MONTH]
    # One entry for each person, with the days and without the reason nor the note
    entries = [item for item in branch.get("/audit/").json() if item["action"].startswith("absence.")]
    assert [(item["action"], item["entity_id"], item["data"]) for item in reversed(entries)] == [("absence.created", person, {"dates": MONTH}) for person in (1, 2, 3)]

    assert branch.put(URL, json=response.json()["undo"]).status_code == 200
    assert state(db) == []


def test_undoing_puts_back_exactly_what_there_was(branch, db, owner_of_a_request):  # noqa: F811
    """A free day, one with a note, one without a reason and one that came from an approved request."""
    request_id = owner_of_a_request
    branch.post("/lock/", json={"employee_id": 1, "locked_date": MONTH[0], "lock_reason": "wish", "note": "Moves house"})
    db.query(Lock).filter(Lock.locked_date == date(2027, 1, 1)).update({"lock_reason": None})
    db.commit()
    before = state(db)
    assert before == [(1, MONTH[0], None, "Moves house", None), (1, MONTH[1], "vacation", None, request_id), (1, MONTH[2], "vacation", None, request_id)]

    for absence in ({"lock_reason": "sick"}, None):  # changing them, and freeing them
        response = branch.put(URL, json={"days": days((1,), MONTH[:5], absence, ids(branch))})
        assert response.status_code == 200, response.json()
        # An illness on a day of a request is still of that request
        assert [row[2:] for row in state(db)] == ([("sick", None, number) for number in (None, request_id, request_id, None, None)] if absence else [])
        undone = branch.put(URL, json=response.json()["undo"])
        assert undone.status_code == 200, undone.json()
        assert state(db) == before


@pytest.fixture
def owner_of_a_request(branch, db):  # noqa: F811
    from app.models import TimeOffRequest
    db.add(TimeOffRequest(kind="vacation", first_date=date(2027, 1, 2), last_date=date(2027, 1, 3), employee_id=1))
    db.commit()
    request_id = db.query(TimeOffRequest).one().id
    db.rollback()
    assert branch.post(f"/request/{request_id}/approve", json={}).status_code == 200
    return request_id


def test_an_absence_does_not_come_from_any_request(branch, db, owner_of_a_request):  # noqa: F811
    request_id = owner_of_a_request
    free = {"days": days((1,), MONTH[1:3], None, ids(branch))}
    undo = branch.put(URL, json=free).json()["undo"]
    for person, day in ((2, MONTH[1]), (1, MONTH[3])):  # of somebody else, and out of its days
        response = branch.put(URL, json={"days": days((person,), [day], {"lock_reason": "vacation", "request_id": request_id})})
        assert (response.status_code, response.json()) == (409, CHANGED)
    assert branch.put(URL, json={"days": days((1,), [MONTH[1]], {"lock_reason": "vacation", "request_id": 99})}).status_code == 409
    # The approval was withdrawn in the meantime: its days do not come back
    assert branch.post(f"/request/{request_id}/reject", json={}).status_code == 200
    assert branch.put(URL, json=undo).status_code == 409
    assert state(db) == []


def test_a_day_does_not_stay_with_a_request_that_was_withdrawn(branch, db, owner_of_a_request):  # noqa: F811
    """As if it had been withdrawn between reading the days and saving them."""
    from app.models import TimeOffRequest
    seen = ids(branch)
    db.query(TimeOffRequest).update({"status": "rejected"})
    db.commit()
    assert branch.put(URL, json={"days": days((1,), MONTH[1:3], {"lock_reason": "sick"}, seen)}).status_code == 200
    assert [row[2:] for row in state(db)] == [("sick", None, None)] * 2


def test_an_absence_that_was_not_seen_is_not_replaced(branch, db):  # noqa: F811
    branch.post("/lock/", json={"employee_id": 2, "locked_date": MONTH[3], "lock_reason": "sick"})
    before = state(db)
    for absence in ({"lock_reason": "vacation"}, None):
        response = branch.put(URL, json={"days": days((1, 2), MONTH[:7], absence)})
        assert (response.status_code, response.json()) == (409, CHANGED)
    # Nor one that is no longer there, or another one
    assert branch.put(URL, json={"days": days((1,), MONTH[:1], {"lock_reason": "wish"}, {(1, MONTH[0]): 77})}).status_code == 409
    assert state(db) == before


def test_shifts_are_never_deleted_and_have_to_be_seen(branch, db):  # noqa: F811
    first = branch.post("/shift/", json=shift()).json()["id"]
    week = [str(date.fromisoformat(MONDAY) + timedelta(days=number)) for number in range(7)]
    update = {"days": days((1, 2), week, {"lock_reason": "sick"})}
    assert (branch.put(URL, json=update).status_code, state(db)) == (409, [])
    response = branch.put(URL, json={**update, "seen_shifts": [first]})
    assert response.status_code == 200
    assert len(state(db)) == 14 and branch.get(f"/shift/{first}").status_code == 200

    # Freeing a day does not need to say anything about its shift; undoing it knows about it
    freed = branch.put(URL, json={"days": days((1, 2), week, None, ids(branch))})
    assert freed.status_code == 200
    assert branch.put(URL, json=freed.json()["undo"]).status_code == 200
    assert len(state(db)) == 14


def test_undoing_does_not_block_a_day_that_has_a_shift_since(branch, db):  # noqa: F811
    branch.post("/lock/", json={"employee_id": 1, "locked_date": MONDAY})
    undo = branch.put(URL, json={"days": days((1,), [MONDAY], None, ids(branch))}).json()["undo"]
    assert branch.post("/shift/", json=shift()).status_code == 201
    assert branch.put(URL, json=undo).status_code == 409
    assert state(db) == []


def test_only_people_of_the_branch(branch, db):  # noqa: F811
    branch.post("/branch/", json={"address": "Street 2", "company_id": 1})
    branch.post("/employee/", json={"name": "Employee 4", "monthly_hours": 120, "branch_id": 2})
    for stranger in (4, 99):
        response = branch.put(URL, json={"days": days((1, stranger), MONTH[:2], {"lock_reason": "wish"})})
        assert (response.status_code, response.json()) == (404, {"error": "Employee not found"})
    assert state(db) == []


@pytest.mark.parametrize("body", [
    {"days": []}, {}, {"days": days((1,), [MONTH[0], MONTH[0]], None)}, {"days": days((1,), ["2027-02-30"], None)}, {"days": days((1,), [MONTH[0]], {"lock_reason": "party"})},
    {"days": days((1,), [MONTH[0]], {"note": "x" * 501})},
])
def test_what_is_not_valid(branch, db, body):  # noqa: F811
    assert branch.put(URL, json=body).status_code == 422
    assert state(db) == []


def test_what_is_blocked_is_respected_by_the_planner(branch, db):  # noqa: F811
    branch.put(URL, json={"days": days((1, 2), MONTH[3:6], {"lock_reason": "vacation"})})
    response = branch.post("/branch/1/schedule/generate", json={"week_start": MONDAY})
    assert response.status_code == 201, response.json()
    assert {item["employee_id"] for item in response.json()["shifts"] if item["date"] in MONTH[3:6]} == {3}
