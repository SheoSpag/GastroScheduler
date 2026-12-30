"""Roles of the employees, moves between branches, ranges of shifts and the limits of the fields."""
from datetime import datetime, time, timedelta

import pytest

from app.crud import employee as employees
from app.utils.clock import utcnow
from tests.conftest import TODAY

YESTERDAY, TOMORROW = TODAY - timedelta(days=1), TODAY + timedelta(days=1)


@pytest.fixture
def branch(client):
    """Two branches, each with an area and two roles. The employee 1 has the roles 1 and 2, of the first one."""
    for number in (1, 2):
        client.post("/branch/", json={"address": f"Street {number}", "company_id": 1})
        client.post("/area/", json={"opening_time": "00:00", "closing_time": "00:00", "minimum_staff": 1, "maximum_staff": 2, "name": "Bar", "branch_id": number})
        for name in ("Bartender", "Waiter"):
            client.post("/role/", json={"name": name, "area_id": number})
    client.post("/employee/", json={"name": "Ana", "monthly_hours": 120, "branch_id": 1})
    for role_id in (2, 1):
        client.post(f"/employee/1/role/{role_id}")
    return client

def add_shift(client, day, role_id=1, hour=10):
    data = {"start_date_time": f"{day}T{hour}:00:00", "end_date_time": f"{day}T{hour + 4}:00:00", "date": str(day), "role_id": role_id, "employee_id": 1}
    response = client.post("/shift/", json=data)
    assert response.status_code == 201
    return response.json()


def test_roles_of_the_branch_and_its_employees(branch):
    assert branch.get("/branch/1/roles").json() == [{"id": 1, "name": "Bartender", "area_id": 1, "is_management": False}, {"id": 2, "name": "Waiter", "area_id": 1, "is_management": False}]
    branch.post("/employee/", json={"name": "Without roles", "monthly_hours": 120, "branch_id": 1})
    assert [employee["role_ids"] for employee in branch.get("/branch/1/employees").json()] == [[1, 2], []]
    branch.delete("/area/2")
    response = branch.get("/branch/2/roles")
    assert (response.status_code, response.json()) == (200, [])


def test_remove_a_role(branch):
    add_shift(branch, YESTERDAY - timedelta(days=1), role_id=1)
    add_shift(branch, TOMORROW, role_id=2)

    response = branch.delete("/employee/1/role/2")
    assert (response.status_code, response.json()) == (409, {"error": "The employee still has upcoming shifts with that role"})
    assert branch.delete("/employee/1/role/1").status_code == 204
    response = branch.delete("/employee/1/role/1")
    assert (response.status_code, response.json()) == (404, {"error": "The employee does not have that role"})
    assert [role["id"] for role in branch.get("/employee/1/roles").json()] == [2]


def test_move_an_employee(branch):
    shift = add_shift(branch, TOMORROW)
    response = branch.patch("/employee/1", json={"branch_id": 2, "name": "New"})
    assert (response.status_code, response.json()) == (409, {"error": "The employee still has upcoming shifts in the current branch"})
    assert branch.get("/employee/1").json()["name"] == "Ana"

    branch.delete(f"/shift/{shift['id']}")
    add_shift(branch, YESTERDAY)
    assert branch.patch("/employee/1", json={"branch_id": 2}).json()["branch_id"] == 2
    assert branch.get("/employee/1/roles").status_code == 204
    assert branch.post("/employee/1/role/3").status_code == 201
    # What was worked stays in the branch where it was worked
    period = {"from": str(YESTERDAY), "to": str(YESTERDAY)}
    assert len(branch.get("/branch/1/shifts", params=period).json()) == 1
    assert branch.get("/branch/2/shifts", params=period).json() == []


def test_shifts_of_a_period(branch):
    # Saved out of order
    ids = {day: add_shift(branch, f"2027-01-{day:02}")["id"] for day in (12, 4, 10, 11)}
    def ask(first, last):
        response = branch.get("/branch/1/shifts", params={"from": first, "to": last})
        return [shift["id"] for shift in response.json()] if response.status_code == 200 else response.json()

    assert ask("2027-01-04", "2027-01-11") == [ids[4], ids[10], ids[11]]
    assert ask("2027-01-05", "2027-01-09") == []
    assert len(ask("2027-01-01", "2027-03-03")) == 4  # 62 days
    assert ask("2027-01-01", "2027-03-04") == {"error": "The range cannot be longer than 62 days"}
    assert ask("2027-01-02", "2027-01-01") == {"error": "The end of the range must not be before its start"}
    assert branch.get("/branch/1/shifts").status_code == 422
    assert branch.get("/branch/1/shifts", params={"from": "2027-01-01", "to": "2027-03-04"}).status_code == 422


def test_the_wage_is_optional(branch):
    employee = branch.get("/employee/1").json()
    assert employee["hourly_wage"] is None
    assert branch.patch("/employee/1", json={"hourly_wage": 12.5}).json()["hourly_wage"] == 12.5
    assert branch.patch("/employee/1", json={"name": "Eva"}).json()["hourly_wage"] == 12.5
    assert branch.patch("/employee/1", json={"hourly_wage": None}).json() == {**employee, "name": "Eva"}
    for wage in ("1e999", "NaN", "Infinity"):
        assert branch.patch("/employee/1", content=f'{{"hourly_wage": {wage}}}', headers={"Content-Type": "application/json"}).status_code == 422


@pytest.mark.parametrize("url, field, longest", [
    ("/company/1", "name", 120), ("/area/1", "name", 120), ("/role/1", "name", 120), ("/employee/1", "name", 120), ("/branch/1", "address", 255), ("/lock/1", "note", 500),
])
def test_texts(branch, url, field, longest):
    branch.post("/lock/", json={"locked_date": "2027-01-04", "employee_id": 1})
    def save(text):
        return branch.request("PUT" if "company" in url else "PATCH", url, json={field: text})

    assert save(f"  {'ñ' * longest}\t").json()[field] == "ñ" * longest
    assert save("x" * (longest + 1)).status_code == 422
    assert save("zero \u0000 byte").status_code == 422
    if field != "note":
        assert save("   ").status_code == 422
        assert save("two\nlines").status_code == 422
    if field == "address":
        assert save(" ab ").status_code == 422
    assert branch.get(url).json()[field] == "ñ" * longest


@pytest.mark.parametrize("value", ["10:00:30", "10:00:00.5", "10:00Z", "10:00+02:00", "25:00"])
def test_opening_hours_are_local_and_in_whole_minutes(branch, value):
    assert branch.patch("/area/1", json={"opening_time": value}).status_code == 422
    assert branch.patch("/branch/1/settings/1", json={"closing": value}).status_code == 422


def test_a_lock_tells_when_it_was_created(branch):
    created = branch.post("/lock/", json={"locked_date": "2027-01-04", "employee_id": 1}).json()
    assert created["created_date"][:10] == str(utcnow().date())
    assert created["lock_reason"] == "wish"


@pytest.mark.parametrize("url", ["/branch/0", "/branch/2147483647", "/branch/1/settings/7"])
def test_ids_that_do_not_exist(branch, url):
    assert branch.get(url).status_code == 404

@pytest.mark.parametrize("url", ["/branch/-1", "/branch/2147483648", "/branch/x", "/area/?skip=99999999999999999999"])
def test_ids_that_cannot_exist(branch, url):
    assert branch.get(url).status_code == 422


def test_a_shift_is_upcoming_until_it_ends(branch, monkeypatch):
    add_shift(branch, TODAY, role_id=2)
    for hour, code in ((9, 409), (13, 409), (14, 204)):
        monkeypatch.setattr(employees, "now", lambda company, hour=hour: datetime.combine(TODAY, time(hour)))
        assert branch.delete("/employee/1/role/2").status_code == code, hour


def test_pinning_a_shift_that_breaks_a_rule(branch):
    """It changes nothing of the shift, so there is nothing to check."""
    shift = add_shift(branch, TOMORROW)
    branch.post("/lock/", json={"locked_date": str(TOMORROW), "employee_id": 1})
    assert branch.patch(f"/shift/{shift['id']}", json={"is_pinned": True}).json()["is_pinned"] is True
    assert branch.patch(f"/shift/{shift['id']}", json={"end_date_time": f"{TOMORROW}T15:00:00"}).status_code == 409


@pytest.mark.parametrize("separator", ["\n", "\r", "\x85", "\u2028", "\u2029"])
def test_names_are_one_line(branch, separator):
    """Python cuts a text at any of them, and the subject of an email cannot have two lines."""
    assert branch.patch("/employee/1", json={"name": f"An{separator}a"}).status_code == 422
    assert branch.patch("/employee/1", json={"name": f"Ana{separator}"}).json()["name"] == "Ana"
