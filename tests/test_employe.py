import pytest

from app.models import AuditEntry, EmployeeBonus


def test_create_employee(client):
    branch_data = {"address": "Fake Street 123", "company_id": 1}
    client.post("/branch/", json=branch_data)
    
    employee_data = {"name": "Test Employee", "hourly_wage": 10.0, "monthly_hours": 120, "branch_id": 100}
    
    result = client.post("/employee/", json=employee_data)
    
    assert result.status_code == 404
    
    employee_data = {"name": "Test Employee", "hourly_wage": 10.0, "monthly_hours": 120, "branch_id": 1}
    
    result = client.post("/employee/", json=employee_data)

    assert result.status_code == 201
    
    employee = result.json()

    assert employee["name"] == "Test Employee"
    assert employee["id"] == 1

def test_delete_employee(client):
    branch_data = {"address": "Fake Street 123", "company_id": 1}
    client.post("/branch/", json=branch_data)
    employee_data = {"name": "Test Employee", "hourly_wage": 10.0, "monthly_hours": 120, "branch_id": 1}
    client.post("/employee/", json=employee_data)
    
    result = client.delete("/employee/10")
    
    assert result.status_code == 404
    
    result = client.delete("/employee/1")
    
    assert result.status_code == 200
    
    deleted_employee = result.json()
    
    assert deleted_employee["name"] == "Test Employee"

def test_update_employee(client, other_company):
    branch_data = {"address": "Fake Street 123", "company_id": 1}
    client.post("/branch/", json=branch_data)
    other_company.post("/branch/", json={"address": "Street Fake 456", "company_id": 2})
    branch_data = {"address": "Street Fake 789", "company_id": 1}
    client.post("/branch/", json=branch_data)
    
    employee_data = {"name": "Test Employee", "hourly_wage": 10.0, "monthly_hours": 120, "branch_id": 1}
    
    new_employee_data = {"name": "Updated Employee", "hourly_wage": 10.0, "monthly_hours": 120, "branch_id": 2}
    
    result = client.patch("/employee/1", json=new_employee_data)
    
    assert result.status_code == 404
    
    client.post("/employee/", json=employee_data)
    
    result = client.patch("/employee/1", json=new_employee_data)
    
    assert result.status_code == 404
    assert result.json() == {"error": "Branch not found"}
    
    new_employee_data = {"name": "Updated Employee", "hourly_wage": 10.0, "monthly_hours": 120, "branch_id": 3}
    
    result = client.patch("/employee/1", json=new_employee_data)
    
    assert result.status_code == 200
    
    updated_employee = result.json()
    
    assert updated_employee["name"] == "Updated Employee"
    assert updated_employee["branch_id"] == 3

def test_asign_employee_role(client):
    branch_data = {"address": "Fake Street 123", "company_id": 1}
    client.post("/branch/", json=branch_data)
    branch_data = {"address": "Fake Street 456", "company_id": 1}
    client.post("/branch/", json=branch_data)
    area_data = {"opening_time": "00:00:00","closing_time": "00:00:00","minimum_staff": 1,"maximum_staff": 5,"name": "Bar","branch_id": 1}    
    client.post("/area/", json=area_data)
    area_data = {"opening_time": "00:00:00","closing_time": "00:00:00","minimum_staff": 1,"maximum_staff": 5,"name": "Bar 2","branch_id": 2}    
    client.post("/area/", json=area_data)
    role_data = {"name": "Bar", "area_id": 1 }
    client.post("/role/", json=role_data)
    role_data = {"name": "Bar", "area_id": 2 }
    client.post("/role/", json=role_data)
    employee_data = {"name": "Test Employee", "hourly_wage": 10.0, "monthly_hours": 120, "branch_id": 1}
    client.post("/employee/", json=employee_data)
    
    result = client.post("/employee/10/role/1")
    
    assert result.status_code == 404
    
    result = client.post("/employee/1/role/10")
    
    assert result.status_code == 404
    
    result = client.post("/employee/1/role/2")
    
    assert result.status_code == 409

    result = client.post("/employee/1/role/1")
    
    assert result.status_code == 201
    
    result = client.get("/employee/1/roles")    
    
    roles = result.json()
    
    assert len(roles) == 1
        
def test_get_employee(client):
    branch_data = {"address": "Fake Street 123", "company_id": 1}
    client.post("/branch/", json=branch_data)
    employee_data = {"name": "Test Employee", "hourly_wage": 10.0, "monthly_hours": 120, "branch_id": 1}
    client.post("/employee/", json=employee_data)
    employee_data = {"name": "Test Employee2", "hourly_wage": 10.0, "monthly_hours": 120, "branch_id": 1}
    client.post("/employee/", json=employee_data)
    
    result = client.get("/employee/10")
    
    assert result.status_code == 404
    
    result = client.get("/employee/1")
    
    assert result.status_code == 200
    
    employee = result.json()
    
    assert employee["name"] == "Test Employee"
    
def test_get_all_employees(client):
    branch_data = {"address": "Fake Street 123", "company_id": 1}
    client.post("/branch/", json=branch_data)
    
    result = client.get("/employee/")
    
    assert result.status_code == 204
    
    employee_data = {"name": "Test Employee", "hourly_wage": 10.0, "monthly_hours": 120, "branch_id": 1}
    client.post("/employee/", json=employee_data)
    employee_data = {"name": "Test Employee2", "hourly_wage": 10.0, "monthly_hours": 120, "branch_id": 1}
    client.post("/employee/", json=employee_data)

    result = client.get("/employee/")
    
    assert result.status_code == 200
    
    employees = result.json()
    
    assert len(employees) == 2
    
def test_get_employee_locks(client):
    branch_data = {"address": "Fake Street 123", "company_id": 1}
    client.post("/branch/", json=branch_data)
    
    employee_data = {"name": "Test Employee", "hourly_wage": 10.0, "monthly_hours": 120, "branch_id": 1}
    employee_data2 = {"name": "Test Employee2", "hourly_wage": 10.0, "monthly_hours": 120, "branch_id": 1}
    client.post("/employee/", json=employee_data)
    client.post("/employee/", json=employee_data2)
    
    response = client.get("/employee/1/lock")
    
    assert response.status_code == 204
    
    lock_data = {"locked_date": "2025-12-15", "employee_id": 1 }
    client.post("/lock/", json=lock_data)
    lock_data = {"locked_date": "2025-12-16", "employee_id": 1 }
    client.post("/lock/", json=lock_data)
    
    response = client.get("/employee/1/lock/")
    
    assert response.status_code == 200
    
    locks = response.json()
    
    assert len(locks) == 2

def test_get_employee_role(client):
    branch_data = {"address": "Fake Street 123", "company_id": 1}
    client.post("/branch/", json=branch_data)
    branch_data = {"address": "Fake Street 456", "company_id": 1}
    client.post("/branch/", json=branch_data)
    area_data = {"opening_time": "00:00:00","closing_time": "00:00:00","minimum_staff": 1,"maximum_staff": 5,"name": "Bar","branch_id": 1}    
    client.post("/area/", json=area_data)
    area_data = {"opening_time": "00:00:00","closing_time": "00:00:00","minimum_staff": 1,"maximum_staff": 5,"name": "Managment","branch_id": 1}    
    client.post("/area/", json=area_data)
    role_data = {"name": "Bar", "area_id": 1 }
    client.post("/role/", json=role_data)
    role_data = {"name": "Bar Managment", "area_id": 1 }
    client.post("/role/", json=role_data)
    employee_data = {"name": "Test Employee", "hourly_wage": 10.0, "monthly_hours": 120, "branch_id": 1}
    client.post("/employee/", json=employee_data)
    client.post("/employee/1/role/1")
    client.post("/employee/1/role/2")
    
    result = client.get("/employee/1/roles")    
    
    roles = result.json()
    
    assert len(roles) == 2


@pytest.fixture
def branch(client):
    client.post("/branch/", json={"address": "Fake Street 123", "company_id": 1})
    return client

ANA = {"name": "Ana", "monthly_hours": 160, "branch_id": 1}


def test_somebody_is_paid_by_the_hour_or_by_the_month(branch):
    ana = branch.post("/employee/", json={**ANA, "hourly_wage": 14.5}).json()
    assert (ana["pay_type"], ana["hourly_wage"], ana["monthly_salary"]) == ("hourly", 14.5, None)

    # The amount of the other way is not kept
    ana = branch.patch("/employee/1", json={"pay_type": "salary", "monthly_salary": 2600}).json()
    assert (ana["pay_type"], ana["hourly_wage"], ana["monthly_salary"]) == ("salary", None, 2600)
    ana = branch.patch("/employee/1", json={"pay_type": "hourly"}).json()
    assert (ana["pay_type"], ana["hourly_wage"], ana["monthly_salary"]) == ("hourly", None, None)

    luis = branch.post("/employee/", json={**ANA, "name": "Luis", "pay_type": "salary"}).json()
    assert (luis["pay_type"], luis["monthly_salary"]) == ("salary", None)
    assert branch.patch("/employee/2", json={"monthly_salary": 2000}).json()["monthly_salary"] == 2000
    assert branch.patch("/employee/2", json={"monthly_salary": None}).json()["monthly_salary"] is None

    for wrong in ({"hourly_wage": 10}, {"pay_type": "hourly", "monthly_salary": 10}, {"pay_type": "weekly"}, {"monthly_salary": -1}, {"monthly_salary": 1e12}):
        assert branch.patch("/employee/2", json=wrong).status_code == 422, wrong
    assert branch.post("/employee/", json={**ANA, "monthly_salary": 2000}).json() == {"error": "That amount is not for the way they are paid"}
    assert len(branch.get("/branch/1/employees").json()) == 2


def test_the_bonuses_of_somebody(branch, db):
    branch.post("/employee/", json={**ANA, "hourly_wage": 14.5})
    def save(*bonuses):
        return branch.put("/employee/1/bonuses", json={"bonuses": list(bonuses)})
    def saved():
        return branch.get("/branch/1/base", params={"since": "2027-01-01"}).json()["employees"][0]["bonuses"]
    assert saved() == []

    weekend = {"kind": "percent", "amount": 25, "week_days": [6, 5, 6]}
    night = {"kind": "per_hour", "amount": 2.5, "week_days": [4], "start_time": "22:00:00", "end_time": "02:00:00"}
    christmas = {"kind": "per_shift", "amount": 40, "on_date": "2027-12-25"}
    nothing = {"week_days": None, "on_date": None, "start_time": None, "end_time": None}
    expected = [{**nothing, **weekend, "week_days": [5, 6]}, {**nothing, **night}, {**nothing, **christmas}]
    response = save(weekend, night, christmas)
    assert (response.status_code, response.json()["bonuses"]) == (200, expected)
    assert saved() == branch.get("/branch/1/employees").json()[0]["bonuses"] == expected
    assert [bonus["kind"] for bonus in branch.get("/employee/1/export").json()["bonuses"]] == ["percent", "per_hour", "per_shift"]
    assert len(branch.get("/company/1/export").json()["employees"][0]["bonuses"]) == 3

    for wrong in (
        {"week_days": None}, {"week_days": []}, {"week_days": [7]}, {"on_date": "2027-12-25"}, {"amount": 0}, {"amount": -5}, {"amount": 1001}, {"kind": "gift"},
        {"start_time": "22:00:00"}, {"end_time": "22:00:00"}, {"start_time": "22:00:00", "end_time": "22:00:00"},
    ):
        assert save({**weekend, **wrong}).status_code == 422, wrong
    assert save(*[christmas] * 21).status_code == 422
    assert saved() == expected

    # What is not sent is deleted
    assert save(christmas).json()["bonuses"] == expected[2:]
    assert db.query(EmployeeBonus).count() == 1
    # The record says that they changed, but not how much
    entry = db.query(AuditEntry).order_by(AuditEntry.id.desc()).first()
    assert (entry.action, entry.entity_id, entry.data) == ("employee.bonuses_updated", 1, {})
    branch.delete("/employee/1")
    assert db.query(EmployeeBonus).count() == 0
