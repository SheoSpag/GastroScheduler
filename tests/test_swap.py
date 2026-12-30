import pytest

from tests.test_schedule import MONDAY, branch, shift  # noqa: F401

TUESDAY, WEDNESDAY = "2027-01-05", "2027-01-06"


@pytest.fixture
def pair(branch):  # noqa: F811
    """Employee 1 on Monday at the bar and employee 2 on Wednesday in the kitchen. Each one only has their own role."""
    branch.post("/area/", json={"opening_time": "12:00:00", "closing_time": "20:00:00", "minimum_staff": 1, "maximum_staff": 2, "name": "Kitchen", "branch_id": 1})
    branch.post("/role/", json={"name": "Cook", "area_id": 2})
    branch.post("/employee/2/role/2")
    branch.delete("/employee/2/role/1")
    assert branch.post("/shift/", json=shift()).status_code == 201
    assert branch.post("/shift/", json=shift(day=WEDNESDAY, start="13:00:00", end="19:00:00", employee_id=2, role_id=2)).status_code == 201
    return branch

ROLES = [{"employee_id": 2, "role_id": 1}, {"employee_id": 1, "role_id": 2}]


def swap(client, first=1, second=2, **kwargs):
    versions = {number: client.get(f"/shift/{number}").json()["version"] for number in (first, second)}
    return client.post(f"/shift/{first}/swap", json={"version": versions[first], "other_id": second, "other_version": versions[second], **kwargs})

def state(client):
    """Everything that a swap can change."""
    shifts = [{key: value for key, value in item.items() if key != "version"} for item in client.get("/shift/").json()]
    return sorted(shifts, key=lambda item: item["id"]), {number: sorted(role["id"] for role in client.get(f"/employee/{number}/roles").json()) for number in (1, 2, 3)}

def actions(client):
    return [item["action"] for item in client.get("/audit/").json()]


def test_only_the_people_change(branch):  # noqa: F811
    branch.post("/shift/", json=shift())
    branch.post("/shift/", json=shift(day=WEDNESDAY, start="12:00:00", employee_id=2))
    before = [branch.get(f"/shift/{number}").json() for number in (1, 2)]

    response = swap(branch)
    assert response.status_code == 200, response.json()
    body = response.json()
    assert body["added_roles"] == []
    for was, now, employee_id in zip(before, (body["shift"], body["other"]), (2, 1)):
        assert now == {**was, "employee_id": employee_id, "is_pinned": True, "version": was["version"] + 1}
        assert branch.get(f"/shift/{was['id']}").json() == now


def test_two_shifts_of_the_same_day(branch):  # noqa: F811
    """Each one has a shift that day, which is the one that they give away."""
    branch.post("/shift/", json=shift())
    branch.post("/shift/", json=shift(start="12:00:00", end="18:00:00", employee_id=2))
    assert swap(branch).status_code == 200
    assert [branch.get(f"/shift/{number}").json()["employee_id"] for number in (1, 2)] == [2, 1]


def test_a_role_that_is_missing_is_explained_and_nothing_changes(pair):
    before = state(pair)
    response = swap(pair)
    assert response.status_code == 409
    assert response.json()["error"] == {"message": "The employee does not have the role assigned", "employee": "Employee 2", "employee_id": 2, "role_id": 1}
    # Only one of the two that are missing: the other one is explained, and the first is not added either
    response = swap(pair, add_roles=ROLES[:1])
    assert (response.status_code, response.json()["error"]["employee_id"]) == (409, 1)
    assert state(pair) == before


def test_the_missing_roles_are_added_with_the_swap(pair):
    response = swap(pair, add_roles=ROLES)
    assert response.status_code == 200, response.json()
    assert response.json()["added_roles"] == ROLES
    shifts, roles = state(pair)
    assert [item["employee_id"] for item in shifts] == [2, 1]
    assert roles == {1: [1, 2], 2: [1, 2], 3: [1]}


def test_a_role_that_was_not_missing_is_not_added(branch):  # noqa: F811
    branch.post("/role/", json={"name": "Waiter", "area_id": 1})
    branch.post("/shift/", json=shift())
    branch.post("/shift/", json=shift(day=WEDNESDAY, employee_id=2))
    response = swap(branch, add_roles=[{"employee_id": 1, "role_id": 1}, {"employee_id": 2, "role_id": 2}])
    assert response.json()["added_roles"] == []
    assert state(branch)[1] == {1: [1], 2: [1], 3: [1]}


@pytest.mark.parametrize("obstacle, message, employee_id", [
    (("/lock/", {"locked_date": MONDAY, "employee_id": 2}), "The employee has that day blocked", 2),
    (("/shift/", shift(employee_id=2, role_id=2, start="12:00:00", end="16:00:00")), "The employee already has a shift for that day", 2),
    (("/shift/", shift(day=WEDNESDAY)), "The employee already has a shift for that day", 1),
])
def test_if_one_of_the_two_cannot_nothing_changes(pair, obstacle, message, employee_id):
    assert pair.post(obstacle[0], json=obstacle[1]).status_code == 201
    before = state(pair)
    response = swap(pair, add_roles=ROLES)
    assert response.status_code == 409
    assert response.json()["error"] == {"message": message, "employee": f"Employee {employee_id}", "employee_id": employee_id}
    assert state(pair) == before  # nor were the roles added
    assert "shift.swapped" not in actions(pair)


def test_the_rest_is_checked_on_the_result(branch):  # noqa: F811
    branch.patch("/area/1", json={"opening_time": "00:00:00", "closing_time": "00:00:00"})
    branch.post("/shift/", json=shift(start="06:00:00", end="12:00:00"))                                    # 1, employee 1
    branch.post("/shift/", json=shift(start="17:00:00", end="23:00:00", employee_id=2))                     # 2, employee 2
    branch.post("/shift/", json=shift(day=TUESDAY, start="08:00:00", end="14:00:00"))                       # 3, employee 1
    before = state(branch)
    response = swap(branch)  # employee 1 would end on Monday at 23 and start on Tuesday at 8
    assert (response.status_code, response.json()["error"]["message"]) == (409, "The employee must rest 11 hours between shifts")
    assert state(branch) == before
    # Tuesday against Monday night does fit: what employee 1 gives away does not count
    assert swap(branch, 3, 2).status_code == 409  # both of them on Monday
    branch.delete("/shift/1")
    assert swap(branch, 3, 2).status_code == 200


def test_undoing_leaves_everything_as_it_was(pair):
    pair.patch("/shift/2", json={"is_pinned": True})
    before = state(pair)
    done = swap(pair, add_roles=ROLES).json()
    undo = {"version": done["shift"]["version"], "other_id": 2, "other_version": done["other"]["version"], "is_pinned": False, "other_is_pinned": True, "remove_roles": done["added_roles"]}
    response = pair.post("/shift/1/swap", json=undo)
    assert response.status_code == 200, response.json()
    assert state(pair) == before


def test_undoing_does_not_take_a_role_that_is_being_used(pair):
    done = swap(pair, add_roles=ROLES).json()
    assert pair.post("/shift/", json=shift(day="2027-01-07", employee_id=2)).status_code == 201
    before = state(pair)
    response = swap(pair, is_pinned=False, other_is_pinned=False, remove_roles=done["added_roles"])
    assert (response.status_code, response.json()["error"]) == (409, "The employee still has upcoming shifts with that role")
    assert state(pair) == before


def test_only_the_roles_of_those_two_can_be_removed(branch):  # noqa: F811
    branch.post("/shift/", json=shift())
    branch.post("/shift/", json=shift(day=WEDNESDAY, employee_id=2))
    assert swap(branch, remove_roles=[{"employee_id": 3, "role_id": 1}]).status_code == 200
    assert state(branch)[1][3] == [1]


def test_somebody_else_changed_one_of_them(branch):  # noqa: F811
    branch.post("/shift/", json=shift())
    branch.post("/shift/", json=shift(day=WEDNESDAY, employee_id=2))
    branch.patch("/shift/2", json={"end_date_time": f"{WEDNESDAY}T15:00:00"})
    before = state(branch)
    for first, second in ((1, 2), (2, 1)):
        response = branch.post(f"/shift/{first}/swap", json={"version": 1, "other_id": second, "other_version": 1})
        assert (response.status_code, response.json()["error"]) == (409, "Someone else has just changed this shift. Reload and try again")
    assert state(branch) == before


def test_what_cannot_be_swapped(branch):  # noqa: F811
    branch.post("/shift/", json=shift())
    branch.post("/shift/", json=shift(day=WEDNESDAY))
    assert (swap(branch).status_code, swap(branch).json()["error"]) == (409, "Both shifts are of the same person")
    assert swap(branch, 1, 1).status_code == 409
    assert branch.post("/shift/1/swap", json={"version": 1, "other_id": 99, "other_version": 1}).status_code == 404
    assert branch.post("/shift/99/swap", json={"version": 1, "other_id": 1, "other_version": 1}).status_code == 404
    assert branch.post("/shift/1/swap", json={"other_id": 2}).status_code == 422


def test_two_people_of_different_branches(branch):  # noqa: F811
    """The role belongs to the other branch, so it cannot be added either."""
    branch.post("/branch/", json={"address": "Street 2", "company_id": 1})
    branch.post("/area/", json={"opening_time": "10:00:00", "closing_time": "18:00:00", "minimum_staff": 1, "maximum_staff": 2, "name": "Bar", "branch_id": 2})
    branch.post("/role/", json={"name": "Bartender", "area_id": 2})
    branch.post("/employee/", json={"name": "Employee 4", "monthly_hours": 120, "branch_id": 2})
    branch.post("/employee/4/role/2")
    branch.post("/shift/", json=shift())
    assert branch.post("/shift/", json=shift(day=WEDNESDAY, employee_id=4, role_id=2)).status_code == 201
    response = swap(branch, add_roles=[{"employee_id": 4, "role_id": 1}, {"employee_id": 1, "role_id": 2}])
    assert (response.status_code, response.json()["error"]["message"]) == (409, "The role must belong to the same branch as the employee")
    assert [role["id"] for role in branch.get("/employee/4/roles").json()] == [2]


def test_the_record_has_both_and_no_names(pair):
    swap(pair, add_roles=ROLES)
    entries = [item for item in pair.get("/audit/").json() if item["action"] == "shift.swapped"]
    assert {(item["entity_id"], item["data"]["with_shift"]) for item in entries} == {(1, 2), (2, 1)}
    for item in entries:
        assert item["data"]["before"]["employee_id"] != item["data"]["after"]["employee_id"]
        assert "Employee" not in str(item["data"])
    assert actions(pair).count("employee.role_added") >= 2
