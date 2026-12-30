def test_create_area(client):
    area_data = {
        "opening_time": "00:00:00",
        "closing_time": "00:00:00",
        "minimum_staff": 1,
        "maximum_staff": 5,
        "name": "Bar",
        "branch_id": 1
    }    
    
    response = client.post("/area/", json=area_data)
    
    assert response.status_code == 404
    
    branch_data = {"address": "Fake Street 123", "company_id": 1}
    client.post("/branch/", json=branch_data)
    
    area_data = {
        "opening_time": "00:00:00",
        "closing_time": "00:00:00",
        "minimum_staff": 5,
        "maximum_staff": 1,
        "name": "Bar",
        "branch_id": 1
    }    
    
    
    response = client.post("/area/", json=area_data)
    
    assert response.status_code == 422
    
    area_data = {
        "opening_time": "00:00:00",
        "closing_time": "00:00:00",
        "minimum_staff": 1,
        "maximum_staff": 5,
        "name": "Bar",
        "branch_id": 1
    }    
    
    response = client.post("/area/", json=area_data)

    assert response.status_code == 201
    
    area = response.json()
    
    assert area["branch_id"] == 1
    
def test_get_all_areas(client):
    branch_data = {"address": "Fake Street 123", "company_id": 1}
    client.post("/branch/", json=branch_data)
    
    response = client.get("/area/")
    
    assert response.status_code == 204
    
    area_data = {
        "opening_time": "00:00:00",
        "closing_time": "00:00:00",
        "minimum_staff": 1,
        "maximum_staff": 5,
        "name": "Bar",
        "branch_id": 1
    }
    
    client.post("/area/", json=area_data)
    
    area_data = {
        "opening_time": "00:00:00",
        "closing_time": "00:00:00",
        "minimum_staff": 1,
        "maximum_staff": 5,
        "name": "Bar",
        "branch_id": 1
    }
    
    client.post("/area/", json=area_data)
    
    response = client.get("/area/")

    assert response.status_code == 200
    
    areas = response.json()
    
    assert len(areas) == 2
    
def test_get_area(client):
    branch_data = {"address": "Fake Street 123", "company_id": 1}
    client.post("/branch/", json=branch_data)
    
    response = client.get("/area/1")
    
    assert response.status_code == 404
    
    area_data = {
        "opening_time": "00:00:00",
        "closing_time": "00:00:00",
        "minimum_staff": 1,
        "maximum_staff": 5,
        "name": "Bar",
        "branch_id": 1
    }
    
    client.post("/area/", json=area_data)
    
    response = client.get("/area/1")
    
    assert response.status_code == 200
    
def test_delete_area(client):
    response = client.delete("/area/1")
    
    assert response.status_code == 404
    
    branch_data = {"address": "Fake Street 123", "company_id": 1}
    client.post("/branch/", json=branch_data)

    area_data = {
        "opening_time": "00:00:00",
        "closing_time": "00:00:00",
        "minimum_staff": 1,
        "maximum_staff": 5,
        "name": "Bar",
        "branch_id": 1
    }
    
    client.post("/area/", json=area_data)

    response = client.delete("/area/1")
    
    assert response.status_code == 200
    
    response = client.delete("/area/1")

    assert response.status_code == 404
    
def test_update_area(client):
    branch_data = {"address": "Fake Street 123", "company_id": 1}
    client.post("/branch/", json=branch_data)

    area_data = {
        "opening_time": "00:00:00",
        "closing_time": "00:00:00",
        "minimum_staff": 1,
        "maximum_staff": 5,
        "name": "Bar",
        "branch_id": 1
    }
    
    client.post("/area/", json=area_data)
    
    new_data = {
        "minimum_staff": 0
    }

    response = client.patch("/area/1", json=new_data)
    
    assert response.status_code == 200
    assert response.json()["minimum_staff"] == 0
    
    new_data = {
        "minimum_staff": 10
    }

    response = client.patch("/area/1", json=new_data)

    assert response.status_code == 422
    assert response.json() == {"error": "Minimum staff cannot be greater than maximum staff"}


def test_the_emoji_of_an_area(client):
    """Without one, the interface takes it from the name. The one chosen by hand stays when the name changes."""
    client.post("/branch/", json={"address": "Fake Street 123", "company_id": 1})
    area = {"opening_time": "00:00:00", "closing_time": "00:00:00", "minimum_staff": 1, "maximum_staff": 5, "name": "Pasta", "branch_id": 1}
    assert client.post("/area/", json=area).json()["emoji"] is None
    assert client.post("/area/", json={**area, "emoji": "🍸"}).json()["emoji"] == "🍸"

    for emoji in ("🍕", "🍽️", "☕", "👩‍🍳", "🇮🇹", "🧑🏽‍🍳"):
        assert client.patch("/area/1", json={"emoji": emoji}).json()["emoji"] == emoji
    for wrong in ("", "Co", "A", "1", "🍕🍝", "🍕a", "<b>", "\u200d", "🍕" * 30):
        assert client.patch("/area/1", json={"emoji": wrong}).status_code == 422

    assert client.patch("/area/1", json={"name": "Pizza"}).json()["emoji"] == "🧑🏽‍🍳"
    assert client.patch("/area/1", json={"emoji": None}).json()["emoji"] is None
