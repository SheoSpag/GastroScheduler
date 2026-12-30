"""How many people each hour needs: what is proposed, what is saved, and what the planner and the review do with it."""
import pytest

from app.models import AuditEntry
from tests.test_schedule import MONDAY, URL, branch, shift  # noqa: F401 - the fixture

DEMAND = "/branch/1/demand"


@pytest.fixture
def lunch_and_dinner(branch):  # noqa: F811
    branch.patch("/area/1", json={"opening_time": "11:00", "closing_time": "23:00", "minimum_staff": 1, "maximum_staff": 3})
    return branch


def peak(start, end, staff, day=4):
    return {"week_day": day, "start_time": f"{start}:00", "end_time": f"{end}:00", "minimum_staff": staff}


def test_a_proposal_does_not_save_anything(lunch_and_dinner):
    client = lunch_and_dinner
    before = client.get("/branch/1/areas").json(), client.get("/branch/1/settings/").json()
    response = client.post(f"{DEMAND}/proposal", json={"days": [{"week_day": 4, "level": 3}, {"week_day": 0, "level": 1}]})
    assert response.status_code == 200
    friday = 4 * 24 * 60
    assert response.json() == [{"area_id": 1, "stretches": [
        {"start": friday + start * 60, "end": friday + end * 60, "staff": staff}
        for start, end, staff in ((12, 13, 2), (13, 15, 3), (15, 16, 2), (18, 19, 2), (19, 21, 3), (21, 22, 2))
    ]}]
    assert (client.get("/branch/1/areas").json(), client.get("/branch/1/settings/").json()) == before


def test_closed_days_and_management_are_not_proposed(lunch_and_dinner):
    client = lunch_and_dinner
    client.patch("/branch/1/settings/4", json={"is_closed": True})
    client.post("/role/", json={"name": "Boss", "area_id": 1, "is_management": True, "own_area": "Management"})
    assert client.post(f"{DEMAND}/proposal", json={"days": [{"week_day": 4, "level": 3}]}).json() == [{"area_id": 1, "stretches": []}]


def test_the_demand_is_saved_all_at_once(lunch_and_dinner, db):
    client = lunch_and_dinner
    client.post("/area/", json={"opening_time": "00:00", "closing_time": "00:00", "minimum_staff": 1, "maximum_staff": 2, "name": "Kitchen", "branch_id": 1})
    peaks = [peak("12:00", "15:00", 2), peak("23:00", "01:30", 5, day=6)]
    response = client.put(DEMAND, json={"days": [{"week_day": 4, "level": 3}], "areas": [{"area_id": 1, "minimum_staff": 0, "peaks": peaks}]})
    assert response.status_code == 200
    bar, kitchen = response.json()
    # What is written is what counts: the most people at once grows with it.
    assert (bar["minimum_staff"], bar["maximum_staff"], [item["minimum_staff"] for item in bar["peaks"]]) == (0, 5, [2, 5])
    assert (kitchen["minimum_staff"], kitchen["maximum_staff"], kitchen["peaks"]) == (1, 2, [])
    assert [day["level"] for day in client.get("/branch/1/settings/").json()] == [None, None, None, None, 3, None, None]
    entry = db.query(AuditEntry).filter(AuditEntry.action == "branch.demand_updated").one()
    assert entry.data == {"areas": 1, "days": 1}

    # Everything or nothing
    wrong = [
        ({"areas": [{"area_id": 1, "minimum_staff": 2, "peaks": []}, {"area_id": 99, "minimum_staff": 1, "peaks": []}]}, 404),
        ({"areas": [{"area_id": 1, "minimum_staff": 2, "peaks": []}, {"area_id": 2, "minimum_staff": 1, "peaks": [peak("12:10", "13:00", 1)]}]}, 422),
        ({"areas": [{"area_id": 1, "minimum_staff": 2, "peaks": []}] * 2}, 422),
        ({"days": [{"week_day": 4, "level": 1}] * 2}, 422), ({"days": [{"week_day": 4, "level": 4}]}, 422), ({"days": [{"week_day": 7, "level": 1}]}, 422),
    ]
    for body, status in wrong:
        assert client.put(DEMAND, json=body).status_code == status, body
    assert client.get("/area/1").json() == bar


def test_the_demand_of_an_area_of_another_branch(lunch_and_dinner):
    client = lunch_and_dinner
    client.post("/branch/", json={"address": "Other street 1", "company_id": 1})
    assert client.put("/branch/2/demand", json={"areas": [{"area_id": 1, "minimum_staff": 0, "peaks": []}]}).status_code == 404
    assert client.get("/area/1").json()["minimum_staff"] == 1


def test_the_planner_follows_what_was_saved(lunch_and_dinner):
    client = lunch_and_dinner
    for day in range(7):
        client.patch(f"/branch/1/settings/{day}", json={"is_closed": day != 4})
    client.put(DEMAND, json={"areas": [{"area_id": 1, "minimum_staff": 0, "peaks": [peak("18:00", "22:00", 2)]}]})
    shifts = client.post(URL, json={"week_start": MONDAY}).json()["shifts"]
    assert [(item["start_date_time"], item["end_date_time"]) for item in shifts] == [("2027-01-08T18:00:00", "2027-01-08T22:00:00")] * 2


def test_the_review_says_who_is_below_the_contract(branch):  # noqa: F811
    week = f"/branch/1/schedule/{MONDAY}"
    assert branch.get(week).json()["below_contract"] == []  # an empty week has nothing to compare
    branch.post("/shift/", json=shift())
    for day in range(4, 11):
        branch.post("/lock/", json={"locked_date": f"2027-01-{day:02}", "employee_id": 3})
    branch.post("/lock/", json={"locked_date": "2027-01-06", "employee_id": 1})
    branch.post("/employee/", json={"name": "Without contract", "monthly_hours": 0, "branch_id": 1})
    found = branch.get(week).json()
    assert found["below_contract"] == [
        {"employee_id": 2, "name": "Employee 2", "hours": 0, "contracted_hours": 27.7, "days_off": 0},
        {"employee_id": 1, "name": "Employee 1", "hours": 6, "contracted_hours": 27.7, "days_off": 1},
    ]
    # It is information: it does not have to be accepted.
    assert branch.post(f"{week}/publish", json={"revision": found["revision"]}).status_code == 201


def test_a_week_without_management_is_generated_and_the_review_says_when(branch):  # noqa: F811
    branch.post("/role/", json={"name": "Boss", "area_id": 1, "is_management": True, "own_area": "Management"})
    branch.patch("/employee/1", json={"role_ids": [1, 2]})
    branch.post("/lock/", json={"locked_date": "2027-01-06", "employee_id": 1})
    branch.patch("/branch/1/settings/6", json={"is_closed": True})
    body = branch.post(URL, json={"week_start": MONDAY}).json()
    # Employees 2 and 3 are enough for the bar, so the first one is always the boss.
    assert {item["role_id"] for item in body["shifts"] if item["employee_id"] == 1} == {2}
    issues = [issue for issue in branch.get(f"/branch/1/schedule/{MONDAY}").json()["issues"]]
    assert {issue["detail"] for issue in issues} == {"There is less management than you asked for"}
    assert "2027-01-06T10:00:00" in {issue["start"] for issue in issues}


def test_preferences_between_areas_reach_the_planner(branch):  # noqa: F811
    branch.post("/area/", json={"opening_time": "10:00", "closing_time": "18:00", "minimum_staff": 1, "maximum_staff": 1, "name": "Kitchen", "branch_id": 1})
    branch.post("/role/", json={"name": "Cook", "area_id": 2})
    for day in (2, 3, 4, 5, 6):
        branch.patch(f"/branch/1/settings/{day}", json={"is_closed": True})
    branch.delete("/employee/3")
    branch.patch("/employee/1", json={"role_ids": [1, 2], "preferred_role_id": 2})
    branch.patch("/employee/2", json={"role_ids": [1, 2], "preferred_role_id": 1})
    shifts = branch.post(URL, json={"week_start": MONDAY}).json()["shifts"]
    assert {(item["employee_id"], item["role_id"]) for item in shifts} == {(1, 2), (2, 1)}
