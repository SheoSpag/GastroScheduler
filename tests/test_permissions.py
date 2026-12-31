"""No route may be reachable by whoever should not use it, including the ones added in the future."""
from datetime import date, datetime, time

import pytest
from fastapi.routing import iter_route_contexts
from fastapi.testclient import TestClient

from app.auth.sessions import get_account, get_employee_account, get_session_account
from app.crud.publication import _revision
from app.auth.scope import visible
from app.db.db import Base
from app.exceptions.customError import CustomError
from app.models import Account, Announcement, Area, AuditEntry, Branch, Company, CoverAnswer, CoverRequest, DaySettings, Employee, EmployeeBonus, Lock, PublishedShift, Role, ScheduleVersion, Shift, TimeEntry, TimeOffRequest
from app.models.account import EMPLOYEE
from main import app
from tests.conftest import add_account, client_of

PUBLIC = {
    ("GET", "/"), ("GET", "/sw.js"), ("GET", "/health"),
    ("GET", "/auth/config"), ("POST", "/auth/signup"), ("POST", "/auth/login"), ("POST", "/auth/token"),
    ("POST", "/auth/verify"), ("POST", "/auth/resend-verification"),
    ("POST", "/auth/forgot-password"), ("POST", "/auth/reset-password"), ("POST", "/auth/confirm-email"),
    ("POST", "/auth/invitation"), ("POST", "/auth/accept-invitation"),
}
DEVELOPMENT_ONLY = {"/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json"}
BEFORE_CHANGING_PASSWORD = {
    ("GET", "/auth/me"), ("POST", "/auth/logout"), ("POST", "/auth/change-password"), ("POST", "/auth/change-email"), ("POST", "/auth/resend-my-verification"), ("POST", "/auth/tour-seen"),
    ("PATCH", "/auth/preferences"), ("POST", "/auth/push"), ("POST", "/auth/push/remove"),
}

NEW_AREA = {"opening_time": "10:00", "closing_time": "18:00", "minimum_staff": 0, "maximum_staff": 2, "name": "New", "branch_id": 1}
WEEK = "2025-07-07"
REVISION = _revision([Shift(employee_id=1, employee=Employee(is_minor=False), role_id=1, start_date_time=datetime(2025, 7, 9, 10), end_date_time=datetime(2025, 7, 9, 15))], [])
NEW_SHIFT = {"start_date_time": "2025-07-14T10:00:00", "end_date_time": "2025-07-14T15:00:00", "date": "2025-07-14", "role_id": 1, "employee_id": 1}
# What the guide would add to a branch that already has an area
SETUP = {"version": 0, "draft": {
    "days": [{"week_day": day, "mode": "free", "level": 2} for day in range(7)], "has_management": False,
    "areas": [{"key": "a1", "name": "New", "minimum_staff": 1, "maximum_staff": 2, "roles": ["New"]}],
    "rules": {"min_shift_minutes": 180, "max_shift_minutes": 600, "min_rest_minutes": 660, "max_days_per_week": 6, "max_week_minutes": 2880, "notice_days": 4, "breaks_paid": False},
}}

# Every route that needs an account, used on the branch 1 of the company 1 (all its rows have the id 1).
# route: (body, what its owner gets, what its manager gets)
REQUESTS = {
    ("GET", "/manager/"): (None, 200, 403),
    ("POST", "/manager/"): ({"email": "new@example.com", "branch_id": 1}, 201, 403),
    ("PATCH", "/manager/{manager_id}"): ({"is_active": False}, 200, 403),
    ("POST", "/manager/{manager_id}/reset-password"): (None, 200, 403),
    ("DELETE", "/manager/{manager_id}"): (None, 204, 403),
    ("GET", "/company/"): (None, 200, 200),
    ("GET", "/company/{company_id}"): (None, 200, 200),
    ("PUT", "/company/{company_id}"): ({"name": "New"}, 200, 403),
    ("GET", "/company/{company_id}/settings"): (None, 200, 200),
    ("PATCH", "/company/{company_id}/settings"): ({"currency": "USD"}, 200, 403),
    ("GET", "/company/{company_id}/export"): (None, 200, 403),
    ("GET", "/audit/"): (None, 200, 403),
    ("GET", "/branch/{branch_id}/schedule/{week_start}"): (None, 200, 200),
    ("POST", "/branch/{branch_id}/schedule/{week_start}/publish"): ({"revision": REVISION}, 201, 201),
    ("POST", "/branch/{branch_id}/schedule/{week_start}/restore"): (None, 200, 200),
    ("GET", "/branch/{branch_id}/schedule/{week_start}/versions"): (None, 200, 200),
    ("GET", "/version/{version_id}"): (None, 200, 200),
    ("GET", "/branch/{branch_id}/requests"): (None, 200, 200),
    ("POST", "/request/{request_id}/approve"): ({"answer": "Ok"}, 200, 200),
    ("POST", "/request/{request_id}/reject"): ({"answer": "No"}, 200, 200),
    ("GET", "/branch/{branch_id}/announcements"): (None, 200, 200),
    ("POST", "/branch/{branch_id}/announcements"): ({"title": "New", "body": "Text"}, 201, 201),
    ("DELETE", "/announcement/{announcement_id}"): (None, 204, 204),
    ("PUT", "/area/{area_id}/peaks"): ({"peaks": [{"week_day": 4, "start_time": "20:00", "end_time": "23:00", "minimum_staff": 2}]}, 200, 200),
    ("PUT", "/employee/{employee_id}/bonuses"): ({"bonuses": [{"kind": "percent", "amount": 25, "week_days": [6]}]}, 200, 200),
    ("POST", "/employee/{employee_id}/invite"): ({"email": "invited@example.com"}, 200, 200),
    ("DELETE", "/employee/{employee_id}/access"): (None, 204, 204),
    ("GET", "/employee/{employee_id}/export"): (None, 200, 200),
    ("GET", "/branch/"): (None, 200, 200),
    ("POST", "/branch/"): ({"address": "New street 1", "company_id": 1}, 201, 403),
    ("GET", "/branch/{branch_id}"): (None, 200, 200),
    ("PATCH", "/branch/{branch_id}"): ({"address": "New street 1"}, 200, 403),
    ("DELETE", "/branch/{branch_id}"): (None, 200, 403),
    ("GET", "/branch/{branch_id}/base"): (None, 200, 200),
    ("GET", "/branch/{branch_id}/employees"): (None, 200, 200),
    ("GET", "/branch/{branch_id}/clock"): (None, 200, 200),
    ("PUT", "/branch/{branch_id}/clock"): ({"enabled": True, "latitude": 52.5, "longitude": 13.4}, 200, 200),
    ("GET", "/branch/{branch_id}/time"): (None, 200, 200),
    ("POST", "/branch/{branch_id}/time"): ({"employee_id": 1, "started_at": "2025-07-08T10:00:00", "ended_at": "2025-07-08T14:00:00"}, 201, 201),
    ("PATCH", "/time/{entry_id}"): ({"version": 1, "review": "fine"}, 200, 200),
    ("GET", "/branch/{branch_id}/covers"): (None, 200, 200),
    ("GET", "/branch/{branch_id}/news"): (None, 200, 200),
    # The only shift ended long ago: see test_cover.py
    ("GET", "/shift/{shift_id}/cover"): (None, 200, 200),
    ("DELETE", "/shift/{shift_id}/cover"): (None, 409, 409),
    ("POST", "/shift/{shift_id}/cover"): ({"version": 1, "is_sick": True, "employee_ids": [1]}, 409, 409),
    ("POST", "/cover/{cover_id}/confirm"): ({"employee_id": 1}, 409, 409),
    ("POST", "/cover/{cover_id}/cancel"): ({}, 409, 409),
    ("GET", "/branch/{branch_id}/locks"): (None, 200, 200),
    ("GET", "/branch/{branch_id}/areas"): (None, 200, 200),
    ("GET", "/branch/{branch_id}/roles"): (None, 200, 200),
    ("GET", "/branch/{branch_id}/shifts"): (None, 200, 200),
    ("POST", "/branch/{branch_id}/demand/proposal"): ({"days": [{"week_day": 4, "level": 3}]}, 200, 200),
    ("PUT", "/branch/{branch_id}/absences"): ({"days": [{"employee_id": 1, "date": "2025-12-16", "absence": {"lock_reason": "sick", "note": "Note"}}]}, 200, 200),
    ("PUT", "/branch/{branch_id}/demand"): ({"days": [{"week_day": 4, "level": 3}], "areas": []}, 200, 200),
    ("GET", "/branch/{branch_id}/guide"): (None, 200, 403),
    ("PUT", "/branch/{branch_id}/guide"): ({"version": 0, "draft": {}}, 200, 403),
    ("POST", "/branch/{branch_id}/guide/preview"): ({"draft": {}, "complete": True}, 200, 403),
    ("POST", "/branch/{branch_id}/guide/apply"): (SETUP, 200, 403),
    ("POST", "/branch/{branch_id}/guide/messages"): ({"version": 0, "text": "Hola"}, 503, 403),  # without a key there is no assistant
    ("GET", "/branch/{branch_id}/settings/"): (None, 200, 200),
    ("GET", "/branch/{branch_id}/settings/{week_day}"): (None, 200, 200),
    ("PATCH", "/branch/{branch_id}/settings/{week_day}"): ({"is_closed": True}, 200, 200),
    ("POST", "/branch/{branch_id}/schedule/generate"): ({"week_start": "2027-01-04"}, 201, 201),
    ("GET", "/employee/"): (None, 200, 200),
    ("POST", "/employee/"): ({"name": "New", "monthly_hours": 100, "branch_id": 1}, 201, 201),
    ("GET", "/employee/{employee_id}"): (None, 200, 200),
    ("PATCH", "/employee/{employee_id}"): ({"name": "New"}, 200, 200),
    ("DELETE", "/employee/{employee_id}"): (None, 200, 200),
    ("GET", "/employee/{employee_id}/lock"): (None, 200, 200),
    ("GET", "/employee/{employee_id}/roles"): (None, 200, 200),
    ("POST", "/employee/{employee_id}/role/{role_id}"): (None, 409, 409),  # they already have it
    ("DELETE", "/employee/{employee_id}/role/{role_id}"): (None, 204, 204),
    ("GET", "/lock/"): (None, 200, 200),
    ("POST", "/lock/"): ({"locked_date": "2025-12-20", "employee_id": 1}, 201, 201),
    ("GET", "/lock/{lock_id}"): (None, 200, 200),
    ("PATCH", "/lock/{lock_id}"): ({"note": "New"}, 200, 200),
    ("DELETE", "/lock/{lock_id}"): (None, 200, 200),
    ("GET", "/area/"): (None, 200, 200),
    ("POST", "/area/"): (NEW_AREA, 201, 201),
    ("GET", "/area/{area_id}"): (None, 200, 200),
    ("PATCH", "/area/{area_id}"): ({"name": "New"}, 200, 200),
    ("DELETE", "/area/{area_id}"): (None, 200, 200),
    ("GET", "/role/"): (None, 200, 200),
    ("POST", "/role/"): ({"name": "New", "area_id": 1}, 201, 201),
    ("GET", "/role/{role_id}"): (None, 200, 200),
    ("PATCH", "/role/{role_id}"): ({"name": "New"}, 200, 200),
    ("DELETE", "/role/{role_id}"): (None, 200, 200),
    ("GET", "/role/{role_id}/employees"): (None, 200, 200),
    ("GET", "/shift/"): (None, 200, 200),
    ("POST", "/shift/"): (NEW_SHIFT, 201, 201),
    ("GET", "/shift/{shift_id}"): (None, 200, 200),
    ("PATCH", "/shift/{shift_id}"): ({"end_date_time": "2025-07-09T17:00:00"}, 200, 200),
    ("POST", "/shift/{shift_id}/swap"): ({"version": 1, "other_id": 2, "other_version": 1}, 409, 404),  # of another branch, which the manager does not see
    ("DELETE", "/shift/{shift_id}"): (None, 200, 200),
    ("GET", "/shift/month/{month_number}/year/{year_number}/employee/{employee_id}"): (None, 200, 200),
}
# What employees use: (body, what they get)
PORTAL = {
    ("GET", "/me/shifts"): (None, 200),
    ("GET", "/me/weeks"): (None, 200),
    ("GET", "/me/absences"): (None, 200),
    ("GET", "/me/requests"): (None, 200),
    ("POST", "/me/requests"): ({"kind": "vacation", "first_date": "2090-01-01", "last_date": "2090-01-07"}, 201),
    ("POST", "/me/requests/{request_id}/cancel"): (None, 200),
    ("GET", "/me/clock"): (None, 200),
    ("POST", "/me/clock/start"): ({"ask": True}, 200),
    ("POST", "/me/clock/break"): (None, 409),
    ("POST", "/me/clock/resume"): (None, 409),
    ("POST", "/me/clock/end"): ({"ask": True}, 409),
    ("GET", "/me/time"): (None, 200),
    ("GET", "/me/covers"): (None, 200),
    ("POST", "/me/covers/{cover_id}/answer"): ({"answer": "yes"}, 409),
    ("GET", "/me/announcements"): (None, 200),
    ("GET", "/me/notifications"): (None, 200),
    ("POST", "/me/notifications/read"): (None, 204),
    ("PATCH", "/me/preferences"): ({"language": "de"}, 200),
    ("GET", "/me/export"): (None, 200),
}
LISTS = [path for (method, path) in REQUESTS if method == "GET" and path.count("/") == 2 and path.endswith("/")]


def routes():
    """(method, path) -> its dependencies, for everything the application answers."""
    found = {}
    for route in iter_route_contexts(app.routes):
        if route.path in DEVELOPMENT_ONLY or route.path == "/assets":
            continue
        for method in route.methods:
            found[method, route.path] = calls_of(route.dependant)
    return found

def calls_of(dependant):
    return {dependant.call}.union(*(calls_of(child) for child in dependant.dependencies))


def test_every_route_needs_an_account_or_is_in_the_public_list():
    found = routes()
    assert PUBLIC | BEFORE_CHANGING_PASSWORD | REQUESTS.keys() | PORTAL.keys() == found.keys()
    for route, dependencies in found.items():
        if route in PUBLIC:
            assert get_session_account not in dependencies, route
        elif route in BEFORE_CHANGING_PASSWORD:
            assert get_session_account in dependencies and get_account not in dependencies, route
        elif route in PORTAL:
            assert get_employee_account in dependencies, route
        else:
            assert get_account in dependencies, route


@pytest.fixture
def world(db):
    """Two companies. The branches 1 and 2 are of the first one and the branch 3 of the other; all have the same inside."""
    companies = [Company(name="Test Company"), Company(name="Other Company")]
    db.add_all(companies)
    db.commit()
    for number, company_id in ((1, 1), (2, 1), (3, 2)):
        area = Area(name=f"Area {number}", opening_time=time(), closing_time=time(), minimum_staff=0, maximum_staff=5)
        role = Role(name=f"Role {number}", area=area)
        employee = Employee(name=f"Employee {number}", hourly_wage=10, monthly_hours=100, roles=[role], bonuses=[EmployeeBonus(kind="per_shift", amount=77, week_days=[5])])
        db.add(Branch(
            address=f"Street {number}", company_id=company_id, areas=[area], employees=[employee],
            days_settings=[DaySettings(week_day=day, opening=time(), closing=time()) for day in range(7)], clock_enabled=True, clock_networks=["203.0.113.7"],
        ))
        db.flush()
        db.add(Lock(locked_date=date(2025, 12, 15), employee=employee))
        db.add(Shift(start_date_time=datetime(2025, 7, 9, 10), end_date_time=datetime(2025, 7, 9, 15), date=date(2025, 7, 9), role=role, employee=employee))
        db.add(TimeOffRequest(kind="vacation", first_date=date(2090, 5, 1), last_date=date(2090, 5, 2), employee=employee, note=f"Note {number}"))
        db.add(Announcement(title=f"Title {number}", body="Text", branch_id=number))
        db.add(ScheduleVersion(branch_id=number, week_start=date(2025, 7, 7), number=1, changes={}, shifts=[PublishedShift(
            start_date_time=datetime(2025, 7, 9, 9), end_date_time=datetime(2025, 7, 9, 15), date=date(2025, 7, 9), break_minutes=0,
            area_name=f"Area {number}", role_name=f"Role {number}", role_id=number, employee_id=number,
        )]))
        db.add(TimeEntry(
            employee=employee, branch_id=number, date=date(2025, 7, 9), started_at=datetime(2025, 7, 9, 8), ended_at=datetime(2025, 7, 9, 13), is_running=False,
            start_proof="nothing", end_proof="network", review="pending",
        ))
        db.add(CoverRequest(
            branch_id=number, shift_id=number, absent_id=number, date=date(2025, 7, 9), start_date_time=datetime(2025, 7, 9, 10), end_date_time=datetime(2025, 7, 9, 15),
            area_name=f"Area {number}", role_name=f"Role {number}", answers=[CoverAnswer(employee_id=number)],
        ))
        db.commit()
    accounts = {
        "manager": add_account(db, "manager1@example.com", 1, branch_id=1),  # the account 1, for /manager/1
        "other manager": add_account(db, "manager2@example.com", 1, branch_id=2),
        "owner": add_account(db, "owner1@example.com", 1),
        "other owner": add_account(db, "owner2@example.com", 2),
        "temporary": add_account(db, "manager3@example.com", 1, branch_id=1, must_change_password=True),
        "disabled": add_account(db, "manager4@example.com", 1, branch_id=1, is_active=False),
        "employee": add_account(db, "employee1@example.com", 1, role=EMPLOYEE, employee_id=1),
        "other employee": add_account(db, "employee3@example.com", 2, role=EMPLOYEE, employee_id=3),
        "disabled employee": add_account(db, "employee2@example.com", 1, role=EMPLOYEE, employee_id=2, is_active=False),
    }
    return {name: client_of(account) for name, account in accounts.items()} | {"nobody": TestClient(app)}


def send(client, route, body, number=1):
    method, path = route
    path = path.replace("{month_number}", "7").replace("{year_number}", "2025").replace("{week_start}", WEEK)
    path = "/".join(str(number) if part.startswith("{") else part for part in path.split("/"))
    params = {"from": "2025-07-01", "to": "2025-07-31"} if path.endswith(("/shifts", "/weeks", "/absences", "/time")) else {"since": "2025-07-01"} if path.endswith("/base") else {"week_start": WEEK} if path.endswith("/news") else None
    headers = {"X-Requested-With": "GastroScheduler"}
    return client.request(method, path, json=body, params=params, headers=headers)

def everything(db):
    db.rollback()
    return {table.name: sorted(map(repr, db.execute(table.select()))) for table in Base.metadata.sorted_tables}


@pytest.mark.parametrize("route", REQUESTS, ids=" ".join)
def test_what_each_account_gets(world, db, route):
    body, for_owner, for_manager = REQUESTS[route]
    before = everything(db)

    for name in ("nobody", "disabled"):
        response = send(world[name], route, body)
        assert (response.status_code, response.json()) == (401, {"error": "Not authenticated"}), name

    response = send(world["temporary"], route, body)
    assert (response.status_code, response.json()) == (403, {"error": "You must change your password first"})

    response = send(world["employee"], route, body)
    assert (response.status_code, response.json()) == (403, {"error": "You do not have permission to do this"})

    if route[1] not in LISTS:
        response = send(world["other owner"], route, body)
        assert response.status_code == 404
        assert response.json() == send(world["owner"], route, change_ids(body), number=999).json()

        response = send(world["other manager"], route, body)
        own_company = route in (("GET", "/company/{company_id}"), ("GET", "/company/{company_id}/settings"))
        assert response.status_code == (200 if own_company else 403 if for_manager == 403 else 404)

    if for_manager == 403:
        response = send(world["manager"], route, body)
        assert (response.status_code, response.json()) == (403, {"error": "You do not have permission to do this"})
    assert everything(db) == before

    if for_manager != 403:
        assert send(world["manager"], route, body).status_code == for_manager

def change_ids(body):
    return body and {key: 999 if key.endswith("_id") else value for key, value in body.items()}


@pytest.mark.parametrize("route", REQUESTS, ids=" ".join)
def test_the_owner_can_do_everything(world, route):
    body, for_owner, _ = REQUESTS[route]
    assert send(world["owner"], route, body).status_code == for_owner


NOT_RECORDED = {
    ("POST", "/branch/{branch_id}/demand/proposal"), ("POST", "/branch/{branch_id}/guide/preview"),  # they answer with a proposal that is not saved
    ("PUT", "/branch/{branch_id}/guide"),  # a draft, which configures nothing until it is applied
}

@pytest.mark.parametrize("route", [route for route, (_, status, _) in REQUESTS.items() if route[0] != "GET" and status < 300 and route not in NOT_RECORDED], ids=" ".join)
def test_every_change_is_recorded(world, db, route):
    """Who did it, and nothing that others should not read."""
    assert send(world["owner"], route, REQUESTS[route][0]).is_success
    entries = db.query(AuditEntry).filter(AuditEntry.company_id == 1).all()
    assert entries and {(entry.actor, entry.account_id) for entry in entries} == {("owner", 3)}
    written = repr([entry.data for entry in entries])
    assert not any(private in written for private in ("Note", "Employee 1", "@", "sick", "vacation"))


@pytest.mark.parametrize("route", PORTAL, ids=" ".join)
def test_what_employees_use(world, db, route):
    body, expected = PORTAL[route]
    before = everything(db)
    for name in ("nobody", "disabled employee"):
        assert send(world[name], route, body).status_code == 401, name
    for name in ("owner", "manager", "other owner"):
        response = send(world[name], route, body)
        assert (response.status_code, response.json()) == (403, {"error": "You do not have permission to do this"}), name
    if "{request_id}" in route[1]:
        assert send(world["other employee"], route, body).json() == send(world["employee"], route, body, number=999).json() == {"error": "Request not found"}
    if "{cover_id}" in route[1]:
        assert send(world["other employee"], route, body).json() == send(world["employee"], route, body, number=999).json() == {"error": "Request not found"}
    assert everything(db) == before
    assert send(world["employee"], route, body).status_code == expected


def test_employees_only_see_what_is_theirs(world):
    def get(name, path):
        return send(world[name], ("GET", path), None).json()

    for name, number in (("employee", 1), ("other employee", 3)):
        [shift] = get(name, "/me/shifts")
        # The published one, which starts at 9, and not the draft, which starts at 10
        assert (shift["area"], shift["branch"], shift["start_date_time"]) == (f"Area {number}", f"Street {number}", "2025-07-09T09:00:00")
        assert [row["title"] for row in get(name, "/me/announcements")] == [f"Title {number}"]
        assert [row["note"] for row in get(name, "/me/requests")] == [f"Note {number}"]
        assert [row["employee_id"] for row in get(name, "/me/time")] == [number]
        export = get(name, "/me/export")
        assert (export["employee"]["id"], export["account"]["email"]) == (number, f"employee{number}@example.com")
        assert "password" not in repr(export) or "must_change_password" in export["account"]
        assert "hashed" not in repr(export)
        # Nor what they earn: the portal never shows it
        assert not {"pay_type", "hourly_wage", "monthly_salary", "bonuses"} & (export.keys() | export["employee"].keys())
        assert "Pay" in export["not_included"]
    me = world["employee"].get("/auth/me").json()
    assert (me["role"], me["settings"], me["branch_id"], me["employee_name"]) == ("employee", None, None, "Employee 1")


def test_the_base_of_a_branch_only_has_that_branch(world, db):
    """The same as its lists, one by one."""
    for name, number in (("owner", 1), ("owner", 2), ("manager", 1), ("other owner", 3)):
        base = world[name].get(f"/branch/{number}/base", params={"since": "2025-12-15"}).json()
        for key, path in (("areas", "areas"), ("roles", "roles"), ("employees", "employees"), ("locks", "locks"), ("settings", "settings/")):
            assert base[key] == world[name].get(f"/branch/{number}/{path}").json(), (name, key)
        assert [row["id"] for row in base["employees"]] == [number]
    assert world["owner"].get("/branch/1/base", params={"since": "2025-12-16"}).json()["locks"] == []
    assert world["owner"].get("/branch/1/base").status_code == 422


def test_the_gateway_to_the_data_rejects_other_roles(world, db):
    """Even if a route forgot to check who it is for."""
    for role in ("employee", "admin", ""):
        with pytest.raises(CustomError) as error:
            visible(db, Account(role=role, company_id=1, branch_id=1), Employee)
        assert error.value.status_code == 403


def test_a_company_export_only_has_that_company(world):
    export = send(world["owner"], ("GET", "/company/{company_id}/export"), None).json()
    assert [branch["id"] for branch in export["branches"]] == [1, 2]
    assert [employee["id"] for employee in export["employees"]] == [1, 2]
    assert {shift["employee_id"] for shift in export["published_shifts"]} == {1, 2}
    assert {account["company_id"] for account in export["accounts"]} == {1}
    assert "hashed" not in repr(export) and "Employee 3" not in repr(export)


@pytest.mark.parametrize("path", LISTS)
def test_lists_only_have_what_is_theirs(world, path):
    def ids(name, **params):
        response = world[name].get(path, params=params)
        return [row["id"] for row in response.json()] if response.status_code == 200 else response.status_code

    if path == "/manager/":
        assert ids("owner") == [1, 2, 5, 6]
        assert ids("other owner") == []
        return
    if path == "/audit/":
        assert (ids("owner"), ids("manager"), ids("other owner")) == ([], 403, [])
        return
    if path == "/company/":
        assert (ids("owner"), ids("manager"), ids("other owner")) == ([1], [1], [2])
        return
    assert (ids("owner"), ids("manager"), ids("other manager"), ids("other owner")) == ([1, 2], [1], [2], [3])
    # They are filtered before they are divided into pages
    assert (ids("owner", skip=1, limit=1), ids("other owner", limit=1), ids("other owner", skip=1)) == ([2], [3], 204)
    for wrong in ({"limit": 0}, {"limit": 501}, {"skip": -1}):
        assert ids("owner", **wrong) == 422


@pytest.mark.parametrize("method, url, body", [
    ("POST", "/area/", {**NEW_AREA, "branch_id": "?"}),
    ("POST", "/role/", {"name": "New", "area_id": "?"}),
    ("POST", "/employee/", {"name": "New", "monthly_hours": 100, "branch_id": "?"}),
    ("POST", "/lock/", {"locked_date": "2025-12-20", "employee_id": "?"}),
    ("POST", "/shift/", {**NEW_SHIFT, "employee_id": "?"}),
    ("POST", "/shift/", {**NEW_SHIFT, "role_id": "?"}),
    ("PATCH", "/shift/1", {"employee_id": "?"}),
    ("PATCH", "/shift/1", {"role_id": "?"}),
    ("POST", "/employee/1/role/?", None),
    ("DELETE", "/employee/1/role/?", None),
])
def test_ids_of_others_inside_a_request(world, db, method, url, body):
    before = everything(db)
    for name, foreign in (("owner", 3), ("manager", 3), ("manager", 2)):
        def ask(number):
            sent = body and {key: number if value == "?" else value for key, value in body.items()}
            return world[name].request(method, url.replace("?", str(number)), json=sent)
        assert ask(foreign).status_code == 404
        assert ask(foreign).json() == ask(999).json()
    assert everything(db) == before


def test_role_and_employee_of_different_branches_of_the_company(world, db):
    owner, before = world["owner"], everything(db)
    assert owner.post("/employee/1/role/2").status_code == 409
    assert owner.post("/shift/", json={**NEW_SHIFT, "role_id": 2}).status_code == 409
    assert owner.patch("/shift/1", json={"employee_id": 2}).status_code == 409
    assert owner.patch("/shift/1", json={"role_id": 2}).status_code == 409
    assert everything(db) == before


def test_a_link_between_branches_saved_long_ago_does_not_allow_shifts(world, db):
    employee = db.get(Employee, 1)
    employee.roles.append(db.get(Role, 2))
    db.commit()
    response = world["owner"].post("/shift/", json={**NEW_SHIFT, "role_id": 2})
    assert response.status_code == 409
    assert response.json() == {"error": "The role must belong to the same branch as the employee"}
    # And the manager of each branch only sees their part of it
    assert [role["id"] for role in world["manager"].get("/employee/1/roles").json()] == [1]
    assert [employee["id"] for employee in world["other manager"].get("/role/2/employees").json()] == [2]


def test_moving_a_branch_or_an_employee(world, db):
    before = everything(db)
    for name, url, body, status_code in (
        ("owner", "/branch/1", {"company_id": 2}, 404),
        ("owner", "/employee/1", {"branch_id": 3}, 404),
        ("manager", "/employee/1", {"branch_id": 2}, 403),
        ("manager", "/employee/1", {"branch_id": 3}, 403),
        ("manager", "/employee/1", {"branch_id": 999}, 403),
        ("owner", "/manager/1", {"branch_id": 3}, 404),
    ):
        assert world[name].patch(url, json=body).status_code == status_code, (name, url, body)
    assert everything(db) == before
    # The same branch is not a move
    assert world["manager"].patch("/employee/1", json={"branch_id": 1, "name": "New"}).status_code == 200


def test_fields_that_cannot_be_changed_are_ignored(world):
    for url, body in (("/area/1", {"branch_id": 3}), ("/role/1", {"area_id": 3}), ("/lock/1", {"employee_id": 3}), ("/employee/1", {"id": 3})):
        before = world["owner"].get(url).json()
        assert world["owner"].patch(url, json=body).status_code == 200
        assert world["owner"].get(url).json() == before
