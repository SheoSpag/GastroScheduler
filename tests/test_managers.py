import pytest
from fastapi.testclient import TestClient

from app.models import Account
from main import app
from tests.conftest import add_account


@pytest.fixture
def branches(client):
    for number in (1, 2):
        client.post("/branch/", json={"address": f"Street {number}", "company_id": 1})
    return client

def create(client, email="Boss@Example.com", branch_id=1):
    response = client.post("/manager/", json={"email": email, "branch_id": branch_id})
    assert response.status_code == 201
    return response.json()

def token_client(email, password):
    client = TestClient(app)
    response = client.post("/auth/token", data={"username": email, "password": password})
    if response.status_code != 200:
        return response
    client.headers["Authorization"] = f"Bearer {response.json()['access_token']}"
    return client


def test_a_manager_must_change_the_temporary_password(branches):
    created = create(branches)
    manager, password = created["manager"], created["temporary_password"]
    assert manager == {"id": 2, "email": "boss@example.com", "branch_id": 1, "is_active": True, "must_change_password": True, "is_verified": False}
    assert len(password) >= 12
    assert password != create(branches, "b@example.com")["temporary_password"]
    assert password not in branches.get("/manager/").text

    client = token_client("boss@example.com", password)
    me = client.get("/auth/me").json()
    assert (me["role"], me["branch_id"], me["company"]["id"], me["must_change_password"]) == ("manager", 1, 1, True)
    assert client.get("/branch/1").json() == {"error": "You must change your password first"}

    assert client.post("/auth/change-password", json={"current_password": password, "new_password": "my own password"}).status_code == 200
    assert client.get("/auth/me").status_code == 401  # that session ended
    client = token_client("boss@example.com", "my own password")
    assert client.get("/branch/1").status_code == 200
    assert client.get("/branch/2").status_code == 404


def test_repeated_email(branches, db):
    create(branches)
    for email in ("boss@example.com", "BOSS@example.com", "owner@example.com"):
        response = branches.post("/manager/", json={"email": email, "branch_id": 1})
        assert (response.status_code, response.json()) == (409, {"error": "Email already registered"})
    assert db.query(Account).count() == 2


def working_manager(owner, db):
    from tests.conftest import PASSWORD
    add_account(db, "boss@example.com", 1, branch_id=1)
    client = token_client("boss@example.com", PASSWORD)
    assert client.get("/branch/1").status_code == 200
    return client

def test_disabling_ends_the_sessions(branches, db):
    client = working_manager(branches, db)
    response = branches.patch("/manager/2", json={"is_active": False})
    assert (response.status_code, response.json()["is_active"]) == (200, False)
    assert client.get("/branch/1").status_code == 401
    branches.patch("/manager/2", json={"is_active": True})
    assert client.get("/branch/1").status_code == 401  # the old session does not come back
    assert isinstance(token_client("boss@example.com", "correct horse battery"), TestClient)

def test_resetting_the_password_ends_the_sessions(branches, db):
    client = working_manager(branches, db)
    response = branches.post("/manager/2/reset-password")
    assert response.status_code == 200
    assert response.json()["manager"]["must_change_password"] is True
    assert client.get("/branch/1").status_code == 401
    assert token_client("boss@example.com", "correct horse battery").status_code == 401
    assert isinstance(token_client("boss@example.com", response.json()["temporary_password"]), TestClient)

def test_deleting_ends_the_sessions(branches, db):
    client = working_manager(branches, db)
    assert branches.delete("/manager/2").status_code == 204
    assert client.get("/branch/1").status_code == 401
    assert branches.delete("/manager/2").json() == {"error": "Manager not found"}

def test_moving_a_manager_takes_effect_at_once(branches, db):
    client = working_manager(branches, db)
    assert branches.patch("/manager/2", json={"branch_id": 2}).json()["branch_id"] == 2
    assert client.get("/branch/1").status_code == 404
    assert client.get("/branch/2").status_code == 200

def test_deleting_the_branch_deletes_its_managers(branches, db):
    client = working_manager(branches, db)
    assert branches.delete("/branch/1").status_code == 200
    assert client.get("/branch/2").status_code == 401
    assert branches.get("/manager/").json() == []

def test_an_owner_is_not_a_manager(branches):
    for method, url in (("PATCH", "/manager/1"), ("DELETE", "/manager/1"), ("POST", "/manager/1/reset-password")):
        assert branches.request(method, url, json={"is_active": False}).status_code == 404
