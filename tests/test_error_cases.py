"""Requests that used to end in a 500 error or to save invalid data."""
import pytest

from app.auth.jwt_auth import create_email_verification_token
from app.models import Account
from tests.conftest import add_account

DAY = "2027-01-04"


@pytest.fixture
def branch(client):
    client.post("/branch/", json={"address": "Fake Street 123", "company_id": 1})
    client.post("/area/", json={"opening_time": "10:00:00", "closing_time": "18:00:00", "minimum_staff": 1, "maximum_staff": 2, "name": "Bar", "branch_id": 1})
    client.post("/role/", json={"name": "Bartender", "area_id": 1})
    client.post("/employee/", json={"name": "Employee", "hourly_wage": 10.0, "monthly_hours": 120, "branch_id": 1})
    client.post("/employee/1/role/1")
    return client


def add_shift_and_lock(client):
    shift = {"start_date_time": f"{DAY}T10:00:00", "end_date_time": f"{DAY}T16:00:00", "date": DAY, "role_id": 1, "employee_id": 1}
    assert client.post("/shift/", json=shift).status_code == 201
    assert client.post("/lock/", json={"locked_date": "2027-01-05", "employee_id": 1}).status_code == 201


def test_delete_employee_with_shifts_and_locks(branch):
    add_shift_and_lock(branch)
    assert branch.delete("/employee/1").status_code == 200
    assert branch.get("/shift/").status_code == 204
    assert branch.get("/lock/").status_code == 204


def test_delete_branch_with_everything_inside(branch, db):
    add_shift_and_lock(branch)
    add_account(db, "manager@example.com", company_id=1, branch_id=1)
    assert branch.delete("/branch/1").status_code == 200
    assert [account.role for account in db.query(Account)] == ["owner"]
    for url in ("/branch/", "/area/", "/role/", "/employee/", "/shift/", "/lock/"):
        assert branch.get(url).status_code == 204


def test_update_lock_to_a_repeated_date(branch):
    for day in (DAY, "2027-01-05"):
        branch.post("/lock/", json={"locked_date": day, "employee_id": 1})
    assert branch.patch("/lock/2", json={"locked_date": DAY}).status_code == 409
    assert branch.patch("/lock/2", json={"locked_date": "2027-01-05", "note": "Trip"}).status_code == 200


def test_invalid_verification_tokens(client):
    nobody = create_email_verification_token(Account(id=999, email="nobody@example.com"))
    for token in ("garbage", "", nobody):
        response = client.post("/auth/verify", json={"token": token, "password": "x"})
        assert response.status_code == 400
        assert response.json() == {"error": "Invalid or expired token"}


@pytest.mark.parametrize("url, data", [
    ("/employee/1", {"monthly_hours": -1}),
    ("/employee/1", {"hourly_wage": -1}),
    ("/area/1", {"minimum_staff": -1}),
    ("/area/1", {"maximum_staff": 0}),
])
def test_negative_values_are_rejected(branch, url, data):
    assert branch.patch(url, json=data).status_code == 422


@pytest.mark.parametrize("url, field", [
    ("/employee/1", "monthly_hours"), ("/area/1", "minimum_staff"), ("/area/1", "opening_time"),
    ("/role/1", "name"), ("/branch/1", "address"), ("/branch/1/settings/1", "opening"),
])
def test_null_leaves_the_value_unchanged(branch, url, field):
    before = branch.get(url).json()
    assert branch.patch(url, json={field: None}).status_code == 200
    assert branch.get(url).json() == before
