def test_companies_are_not_created_or_deleted_by_the_api(client):
    assert client.post("/company/", json={"name": "Test Company"}).status_code == 405
    assert client.delete("/company/1").status_code == 405

def test_get_companies(client, other_company):
    response = client.get("/company/")
    assert response.status_code == 200
    # Only their own
    assert response.json() == [{"id": 1, "name": "Test Company"}]
    
def test_get_one_company(client, other_company):
    response = client.get("/company/1")
    
    assert response.status_code == 200
    company = response.json()
    assert company["id"] == 1
    assert company["name"] == "Test Company"

    for company_id in (2, 100):
        response = client.get(f"/company/{company_id}")
        assert response.status_code == 404
        assert response.json() == {"error": "Company not found"}
    
def test_update_company(client):    
    new_data = {"name": "  Test Company 1 "}
    response = client.put("/company/1", json=new_data)
    
    assert response.status_code == 200
    company = response.json()
    assert company["id"] == 1
    assert company["name"] == "Test Company 1"
    assert client.get("/company/1").json() == company
