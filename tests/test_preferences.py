"""What each person prefers, and the roles of management."""
import pytest

from app.models import AuditEntry, Employee, Shift
from tests.test_schedule import URL

MONDAY, DAY = "2090-01-02", "2090-01-03"  # always to come


@pytest.fixture
def branch(client):
    """Areas 1 (Pasta, roles 1 and 2) and 2 (Salad, role 3), and another branch with the role 4."""
    for number in (1, 2):
        client.post("/branch/", json={"address": f"Street {number}", "company_id": 1})
    for name, branch_id in (("Pasta", 1), ("Salad", 1), ("Other", 2)):
        client.post("/area/", json={"opening_time": "10:00:00", "closing_time": "18:00:00", "minimum_staff": 0, "maximum_staff": 5, "name": name, "branch_id": branch_id})
    for name, area_id in (("Pasta", 1), ("Boss", 1), ("Salad", 2), ("Other", 3)):
        assert client.post("/role/", json={"name": name, "area_id": area_id}).status_code == 201
    return client

def person(client, **values):
    return client.post("/employee/", json={"name": "Ana", "monthly_hours": 160, "branch_id": 1, **values})

def roles(client, number=1):
    return {employee["id"]: employee["role_ids"] for employee in client.get("/branch/1/employees").json()}[number]


def test_somebody_is_saved_with_their_roles_in_one_go(branch, db):
    assert person(branch, role_ids=[3, 1]).status_code == 201
    assert roles(branch) == [1, 3]
    assert branch.patch("/employee/1", json={"role_ids": [2, 3, 3]}).status_code == 200
    assert roles(branch) == [2, 3]
    actions = [(entry.action, entry.data) for entry in db.query(AuditEntry).filter(AuditEntry.action.like("employee.%")).order_by(AuditEntry.id)]
    assert actions[1:] == [("employee.role_added", {"role_id": 1}), ("employee.role_added", {"role_id": 3}), ("employee.role_added", {"role_id": 2}), ("employee.role_removed", {"role_id": 1})]

    # All or nothing
    for wrong, expected in (([1, 4], 409), ([1, 99], 404)):
        assert branch.patch("/employee/1", json={"name": "Eva", "role_ids": wrong}).status_code == expected
    branch.post("/shift/", json={"start_date_time": f"{DAY}T10:00:00", "end_date_time": f"{DAY}T18:00:00", "date": DAY, "employee_id": 1, "role_id": 3})
    response = branch.patch("/employee/1", json={"name": "Eva", "role_ids": [1]})
    assert (response.status_code, response.json()) == (409, {"error": "The employee still has upcoming shifts with that role"})
    assert roles(branch) == [2, 3] and branch.get("/employee/1").json()["name"] == "Ana"
    assert person(branch, name="Luis", role_ids=[4]).status_code == 409
    assert len(branch.get("/branch/1/employees").json()) == 1
    assert branch.patch("/employee/1", json={"name": "Eva"}).status_code == 200 and roles(branch) == [2, 3]


def test_what_somebody_prefers(branch):
    nothing = {"preferred_role_id": None, "preferred_days": None, "preferred_band": None, "management_mode": "preferred"}
    keep = lambda answer: {key: answer.json()[key] for key in nothing}
    assert keep(person(branch, role_ids=[1, 3])) == nothing

    wishes = {"preferred_role_id": 3, "preferred_days": [6, 5, 6], "preferred_band": "evening", "management_mode": "any"}
    assert keep(branch.patch("/employee/1", json=wishes)) == {**wishes, "preferred_days": [5, 6]}
    for wrong in ({"preferred_role_id": 2}, {"preferred_role_id": 99}, {"preferred_days": [7]}, {"preferred_band": "night"}, {"management_mode": "never"}, {"role_ids": [1], "preferred_role_id": 3}):
        assert branch.patch("/employee/1", json=wrong).status_code == 422, wrong
    assert keep(branch.patch("/employee/1", json={"preferred_days": [], "preferred_band": None})) == {**wishes, "preferred_days": None, "preferred_band": None}
    # A role that comes in the same request can be the preferred one
    assert branch.patch("/employee/1", json={"role_ids": [1, 2, 3], "preferred_role_id": 2}).json()["preferred_role_id"] == 2


@pytest.mark.parametrize("lose", ["one", "all at once", "deleted", "area", "branch"])
def test_the_preferred_role_is_always_one_of_theirs(branch, db, lose):
    person(branch, role_ids=[1, 3], preferred_role_id=3, preferred_days=[5])
    answer = {
        "one": lambda: branch.delete("/employee/1/role/3"), "all at once": lambda: branch.patch("/employee/1", json={"role_ids": [1]}),
        "deleted": lambda: branch.delete("/role/3"), "area": lambda: branch.delete("/area/2"), "branch": lambda: branch.patch("/employee/1", json={"branch_id": 2}),
    }[lose]()
    assert answer.status_code in (200, 204)
    db.expire_all()
    assert (db.get(Employee, 1).preferred_role_id, db.get(Employee, 1).preferred_days) == (None, [5])


def test_the_days_of_a_bonus_can_become_preferred(branch):
    person(branch, preferred_days=[0])
    bonuses = [{"kind": "per_hour", "amount": 2, "week_days": [5, 6]}, {"kind": "per_shift", "amount": 20, "on_date": "2027-12-25"}]
    assert branch.put("/employee/1/bonuses", json={"bonuses": bonuses}).json()["preferred_days"] == [0]
    assert branch.put("/employee/1/bonuses", json={"bonuses": bonuses, "prefer_days": True}).json()["preferred_days"] == [0, 5, 6]


def test_management_has_an_area_of_its_own(branch, db):
    """Its minimum can give way, and those of the others never do."""
    refused = {"error": "Management needs an area of its own"}
    response = branch.patch("/role/2", json={"is_management": True})
    assert (response.status_code, response.json()) == (409, refused)
    assert branch.post("/role/", json={"name": "Boss", "area_id": 1, "is_management": True}).json() == refused

    # The role moves with its shifts to an area that opens at the same hours
    person(branch, role_ids=[2])
    shift = branch.post("/shift/", json={"start_date_time": f"{DAY}T10:00:00", "end_date_time": f"{DAY}T18:00:00", "date": DAY, "employee_id": 1, "role_id": 2}).json()
    role = branch.patch("/role/2", json={"is_management": True, "own_area": "Management"}).json()
    assert (role["is_management"], role["area_id"]) == (True, 4)
    area = branch.get("/area/4").json()
    assert (area["name"], area["opening_time"], area["minimum_staff"], area["branch_id"]) == ("Management", "10:00:00", 1, 1)
    assert db.get(Shift, shift["id"]).role_id == 2
    assert [entry.data for entry in db.query(AuditEntry).filter(AuditEntry.action == "role.updated")] == [{"fields": ["area_id", "is_management"]}]

    assert branch.post("/role/", json={"name": "Waiter", "area_id": 4}).json() == refused
    assert branch.post("/role/", json={"name": "Second boss", "area_id": 4, "is_management": True}).json()["area_id"] == 4
    assert branch.post("/role/", json={"name": "Other boss", "area_id": 2, "is_management": True, "own_area": "Office"}).json()["area_id"] == 5
    # Alone in its area, nothing has to move
    assert branch.patch("/role/3", json={"is_management": True, "own_area": "Unused"}).json()["area_id"] == 2
    assert len(branch.get("/branch/1/areas").json()) == 4


def test_the_review_tells_about_management(branch):
    branch.patch("/role/2", json={"is_management": True, "own_area": "Management"})
    person(branch, role_ids=[1, 2])
    branch.post("/shift/", json={"start_date_time": f"{DAY}T10:00:00", "end_date_time": f"{DAY}T18:00:00", "date": DAY, "employee_id": 1, "role_id": 1})
    def issues():
        return [(issue["detail"], issue["name"] or issue["area"]) for issue in branch.get(f"/branch/1/schedule/{MONDAY}").json()["issues"]]
    found = issues()
    assert ("Somebody of management covers another role", "Ana") in found
    assert ("There is less management than you asked for", "Management") in found and "There is less staff than the minimum" not in dict(found)
    branch.patch("/employee/1", json={"management_mode": "any"})
    assert "Somebody of management covers another role" not in dict(issues())


def test_only_management_is_never_planned_elsewhere(branch):
    branch.patch("/role/2", json={"is_management": True, "own_area": "Management"})
    person(branch, role_ids=[1, 2], management_mode="only")
    branch.patch("/area/1", json={"minimum_staff": 1})
    branch.patch("/area/4", json={"minimum_staff": 0})
    assert branch.post(URL, json={"week_start": MONDAY}).status_code == 422


def test_the_planner_gives_the_preferred_role_of_an_area(branch):
    person(branch, role_ids=[1, 2], preferred_role_id=2)
    branch.patch("/area/1", json={"minimum_staff": 1, "opening_time": "10:00:00", "closing_time": "14:00:00"})
    for day in (5, 6):
        branch.patch(f"/branch/1/settings/{day}", json={"is_closed": True})
    shifts = branch.post(URL, json={"week_start": MONDAY}).json()["shifts"]
    assert len(shifts) == 5 and {shift["role_id"] for shift in shifts} == {2}
