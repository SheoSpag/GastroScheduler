"""The guide that sets up a branch: its draft, what is missing, and saving all of it or nothing."""
from datetime import timedelta

import pytest

from app import worker
from app.models import Account, Area, AuditEntry, Company, Role, SetupGuide
from app.utils.clock import utcnow
from tests.conftest import add_account, client_of
from tests.test_schedule import MONDAY

GUIDE = "/branch/1/guide"


@pytest.fixture
def new(client):
    """An owner with a branch that has nothing yet."""
    client.post("/branch/", json={"address": "Fake Street 123", "company_id": 1})
    return client

def day(number, opening="11:00", closing="23:00", **values):
    return {"week_day": number, "mode": "open", "opening": f"{opening}:00", "closing": f"{closing}:00", "level": 2, **values}

def area(key="a1", name="Bar", **values):
    return {"key": key, "name": name, "minimum_staff": 1, "maximum_staff": 3, "roles": ["Bartender"], **values}

RULES = {
    "min_shift_minutes": 240, "max_shift_minutes": 540, "min_rest_minutes": 660, "max_days_per_week": 6, "max_week_minutes": 2880,
    "notice_days": 4, "breaks_paid": False,
}

def draft(**values):
    return {
        "days": [{"week_day": 0, "mode": "closed"}, *(day(number) for number in range(1, 4)), day(4, level=3), day(5, "18:00", "02:00", level=3), day(6, level=1)],
        "areas": [area(), area("m1", "Management", is_management=True, minimum_staff=1, maximum_staff=1, roles=["Shift lead"])],
        "has_management": True, "rules": RULES, **values,
    }

def codes(problems):
    return {(problem["section"], problem["code"], problem["key"]) for problem in problems}

def everything(client):
    base = client.get("/branch/1/base", params={"since": "2025-01-01"}).json()
    return base, client.get("/company/1/settings").json()


def test_a_new_branch_has_nothing_answered(new):
    guide = new.get(GUIDE).json()
    assert (guide["status"], guide["version"], guide["step"], guide["messages"]) == ("new", 0, None, [])
    assert guide["existing"] == {"hours": False, "closed": [], "areas": [], "has_management": False, "rules": False}
    assert codes(guide["problems"]) == {("days", "days_missing", None), ("areas", "areas_missing", None), ("management", "management_missing", None), ("rules", "rules_missing", None)}
    assert guide["assistant"]["available"] is False
    assert [template["is_management"] for template in guide["templates"]].count(True) == 1


def test_the_draft_is_kept_and_configures_nothing(new, db):
    before = everything(new)
    half = {"days": [day(4)], "areas": [area(name="", minimum_staff=None)]}
    saved = new.put(GUIDE, json={"version": 0, "step": "areas", "draft": half})
    assert saved.status_code == 200
    guide = new.get(GUIDE).json()
    assert guide == saved.json()
    assert (guide["status"], guide["step"], guide["draft"]["days"][0]["opening"]) == ("open", "areas", "11:00:00")
    assert {("areas", "name_missing", "a1"), ("areas", "staff_missing", "a1"), ("days", "day_missing", "0")} <= codes(guide["problems"])
    assert everything(new) == before
    # A tab that did not know about it does not overwrite it
    assert new.put(GUIDE, json={"version": 0, "draft": {}}).status_code == 409
    skipped = new.put(GUIDE, json={"version": guide["version"], "status": "skipped", "draft": half}).json()
    assert (skipped["status"], skipped["draft"]) == ("skipped", guide["draft"])
    assert db.query(AuditEntry).filter(AuditEntry.action.like("guide%")).count() == 0


def test_what_cannot_be_a_draft(new):
    for wrong in (
        {"days": [day(7)]}, {"days": [day(0)] * 8}, {"areas": [area(key="<b>")]}, {"areas": [area(name="x" * 121)]}, {"areas": [area(minimum_staff=-1)]},
        {"days": [day(0, level=4)]}, {"areas": [area(name="Bar\nKitchen")]},
    ):
        assert new.put(GUIDE, json={"version": 0, "draft": wrong}).status_code == 422, wrong


def test_applying_sets_up_the_branch(new, db):
    draft_ = draft()
    version = new.put(GUIDE, json={"version": 0, "step": "review", "draft": draft_}).json()["version"]
    preview = new.post(f"{GUIDE}/preview", json={"draft": draft_}).json()
    assert preview["problems"] == []
    done = new.post(f"{GUIDE}/apply", json={"version": version, "draft": draft_})
    assert done.status_code == 200, done.json()
    done = done.json()
    assert (done["status"], done["draft"]["areas"], done["problems"]) == ("done", [], [])
    assert done["existing"] == {"hours": True, "closed": [0], "areas": ["Bar", "Management"], "has_management": True, "rules": True}

    base, settings = everything(new)
    assert [(item["is_closed"], item["opening"], item["closing"], item["level"]) for item in base["settings"]] == [
        (True, "00:00:00", "00:00:00", None), *[(False, "11:00:00", "23:00:00", 2)] * 3, (False, "11:00:00", "23:00:00", 3),
        (False, "18:00:00", "02:00:00", 3), (False, "11:00:00", "23:00:00", 1),
    ]
    bar, management = base["areas"]
    assert (bar["name"], bar["minimum_staff"], bar["maximum_staff"], management["peaks"]) == ("Bar", 1, 3, [])
    assert bar["peaks"] == preview["areas"][0]["peaks"] and max(peak["minimum_staff"] for peak in bar["peaks"]) == 3
    assert {(role["name"], role["is_management"]) for role in base["roles"]} == {("Bartender", False), ("Shift lead", True)}
    assert {key: settings[key] for key in RULES} == RULES

    assert db.query(Account).one().tour_pending is True
    actions = [entry.action for entry in db.query(AuditEntry).order_by(AuditEntry.id)]
    assert actions[-1] == "guide.applied" and {"branch.hours_set", "area.created", "role.created", "company.settings_updated"} <= set(actions)
    assert "Bartender" not in repr([entry.data for entry in db.query(AuditEntry)])


def test_the_first_week_comes_out(new):
    """From an account that has just been created to a schedule, with what the guide proposes."""
    complete = new.post(f"{GUIDE}/preview", json={"draft": {}, "complete": True}).json()["draft"]
    assert new.post(f"{GUIDE}/apply", json={"version": 0, "draft": complete}).status_code == 200
    roles = new.get("/branch/1/roles").json()
    for number in range(1, 13):
        new.post("/employee/", json={"name": f"Employee {number}", "monthly_hours": 170, "branch_id": 1})
        for role in roles:
            new.post(f"/employee/{number}/role/{role['id']}")
    response = new.post("/branch/1/schedule/generate", json={"week_start": MONDAY})
    assert response.status_code == 201, response.json()
    assert response.json()["shifts"]


def test_all_of_it_or_nothing(new, monkeypatch):
    before = everything(new)
    for wrong in (
        {"areas": []}, {"has_management": None}, {"rules": None}, {"days": []}, {"rules": {**RULES, "max_days_per_week": 7}}, {"rules": {**RULES, "min_shift_minutes": 600}},
        {"areas": [area(roles=[]), draft()["areas"][1]]}, {"areas": [area(maximum_staff=0, minimum_staff=0), draft()["areas"][1]]},
        {"areas": [area(), area("a2", " bár "), draft()["areas"][1]]}, {"areas": [area(roles=["Cook", "cook"]), draft()["areas"][1]]},
        {"areas": [area(peaks=[{"week_day": 1, "start_time": "10:10:00", "end_time": "12:00:00", "minimum_staff": 1}]), draft()["areas"][1]]},
        {"areas": [area(opening_time="10:00:00"), draft()["areas"][1]]}, {"has_management": False},
        {"days": [{"week_day": number, "mode": "closed"} for number in range(7)]}, {"days": [day(number, "10:00", "10:00") for number in range(7)]},
    ):
        body = {"version": 0, "draft": draft(**wrong)}
        assert new.post(f"{GUIDE}/preview", json=body).json()["problems"], wrong
        response = new.post(f"{GUIDE}/apply", json=body)
        assert (response.status_code, response.json()) == (422, {"error": "There are answers missing"}), wrong
    assert everything(new) == before and new.get(GUIDE).json()["status"] == "new"

    # Even if it fails at the last thing it does
    from app.crud import guide
    def fail(*_):
        raise guide.CustomError(409, "No")
    monkeypatch.setattr(guide, "change_settings", fail)
    assert new.post(f"{GUIDE}/apply", json={"version": 0, "draft": draft()}).status_code == 409
    assert everything(new) == before and new.get(GUIDE).json()["status"] == "new"


def test_it_never_changes_what_already_exists(new):
    new.post(f"{GUIDE}/apply", json={"version": 0, "draft": draft()})
    new.patch("/company/1/settings", json={"min_rest_minutes": 720})
    before, settings = everything(new)
    guide = new.get(GUIDE).json()
    assert guide["existing"]["rules"] and guide["problems"] == []

    # Somebody who opens it again and answers everything another way
    again = draft(days=[day(number, "08:00", "12:00", level=1) for number in range(7)], areas=[area(name="BAR")], has_management=None)
    response = new.post(f"{GUIDE}/preview", json={"draft": again}).json()
    assert codes(response["problems"]) == {("areas", "name_taken", "a1")}
    again["areas"][0]["name"] = "Kitchen"
    assert new.post(f"{GUIDE}/apply", json={"version": guide["version"], "draft": again}).status_code == 200
    after, settings_after = everything(new)
    assert settings_after == settings and after["settings"] == before["settings"]
    assert after["areas"][:2] == before["areas"] and after["roles"][:2] == before["roles"]
    assert [item["name"] for item in after["areas"]] == ["Bar", "Management", "Kitchen"]
    # The closed Monday stays closed for the new area too
    assert {peak["week_day"] for peak in after["areas"][2]["peaks"]}.isdisjoint({0})

    # And applying the same thing twice does not repeat it
    stale = new.post(f"{GUIDE}/apply", json={"version": guide["version"], "draft": again})
    assert stale.status_code == 409, stale.json()
    assert everything(new)[0] == after


def test_what_is_missing_is_filled_in_and_marked(new):
    half = {
        "days": [{"week_day": 4, "mode": "open", "opening": "19:00:00", "closing": "01:00:00"}, {"week_day": 5, "mode": "open"}],
        "areas": [area("a1", "Cocina", minimum_staff=2, maximum_staff=None, roles=[]), area("a2", "Terraza")],
    }
    response = new.post(f"{GUIDE}/preview", json={"draft": half, "complete": True}).json()
    full = response["draft"]
    assert response["problems"] == []
    assert [item["mode"] for item in full["days"]] == ["closed"] * 4 + ["open", "open", "closed"]
    assert (full["days"][5]["opening"], full["days"][5]["closing"]) == ("19:00:00", "01:00:00")
    kitchen, terrace = full["areas"]
    assert (kitchen["minimum_staff"], kitchen["maximum_staff"], kitchen["roles"]) == (2, 2, ["Cocinero", "Ayudante de cocina"])
    assert terrace["roles"] == ["Bartender"]
    assert (full["has_management"], full["rules"]["min_shift_minutes"]) == (False, new.get("/company/1/settings").json()["min_shift_minutes"])
    assert set(full["suggested"]) == {"day:0", "day:1", "day:2", "day:3", "day:5", "day:6", "level:4", "level:5", "staff:a1", "roles:a1", "management", "rules"}
    # What somebody answered is never marked, and it does not change by asking again
    assert new.post(f"{GUIDE}/preview", json={"draft": full, "complete": True}).json()["draft"] == full
    assert new.get(GUIDE).json()["status"] == "new"


@pytest.mark.parametrize("mode, named, others", [("closed", "closed", "open"), ("free", "free", "closed")])
def test_the_days_that_nobody_named(new, mode, named, others):
    """"We close on Mondays" says that it opens on the others. Naming one that it opens says the contrary."""
    full = new.post(f"{GUIDE}/preview", json={"draft": {"days": [{"week_day": 0, "mode": mode}]}, "complete": True}).json()["draft"]
    assert [item["mode"] for item in full["days"]] == [named] + [others] * 6
    assert {mark for mark in full["suggested"] if mark.startswith("day:")} == {f"day:{number}" for number in range(1, 7)}

def test_the_busiest_hours_after_midnight(new):
    night = draft(areas=[area(maximum_staff=2)], has_management=False)
    night["days"][5] |= {"rush": [{"start": "00:00:00", "end": "01:00:00"}], "opening": "20:00:00"}
    [bar] = new.post(f"{GUIDE}/preview", json={"draft": night}).json()["areas"]
    saturday = 5 * 1440
    assert bar["days"][5] == [{"start": saturday + 1440, "end": saturday + 1500, "staff": 2}]
    assert {"week_day": 6, "start_time": "00:00:00", "end_time": "01:00:00", "minimum_staff": 2} in bar["peaks"]


def test_numbers_written_by_hand_are_the_ones_that_count(new):
    written = [{"week_day": 4, "start_time": "12:00:00", "end_time": "16:00:00", "minimum_staff": 5}]
    new.post(f"{GUIDE}/apply", json={"version": 0, "draft": draft(areas=[area(peaks=written)], has_management=False)})
    guide = new.get(GUIDE).json()
    assert (guide["draft"]["has_management"], guide["problems"]) == (False, [])
    [bar] = new.get("/branch/1/areas").json()
    assert (bar["maximum_staff"], [(peak["week_day"], peak["minimum_staff"]) for peak in bar["peaks"]]) == (5, [(4, 5)])


def test_the_rules_are_of_the_company(new):
    """The guide of a second branch does not ask for them, nor changes them."""
    new.post(f"{GUIDE}/apply", json={"version": 0, "draft": draft()})
    new.post("/branch/", json={"address": "Other Street 1", "company_id": 1})
    guide = new.get("/branch/2/guide").json()
    assert guide["status"] == "new" and guide["existing"]["rules"] and "rules" not in {problem["section"] for problem in guide["problems"]}
    other = draft(rules={**RULES, "notice_days": 14})
    before = everything(new)[1]
    assert new.post("/branch/2/guide/apply", json={"version": 0, "draft": other}).status_code == 200
    assert everything(new)[1] == before


def test_the_tour(new, db):
    assert new.get("/auth/me").json()["tour_pending"] is False
    new.post(f"{GUIDE}/apply", json={"version": 0, "draft": draft()})
    assert new.get("/auth/me").json()["tour_pending"] is True
    assert new.post("/auth/tour-seen").json()["tour_pending"] is False
    assert new.get("/auth/me").json()["tour_pending"] is False
    # Whoever has just been invited to run a branch sees it too
    new.post("/manager/", json={"email": "manager@example.com", "branch_id": 1})
    assert db.query(Account).filter(Account.email == "manager@example.com").one().tour_pending is True


def test_only_the_owner_of_the_company(new, other_company, db):
    manager = client_of(add_account(db, "manager@example.com", 1, branch_id=1))
    for method, path, body in (("GET", "", None), ("PUT", "", {"version": 0, "draft": {}}), ("POST", "/preview", {"draft": {}}), ("POST", "/apply", {"version": 0, "draft": draft()})):
        assert manager.request(method, GUIDE + path, json=body).status_code == 403
        assert other_company.request(method, GUIDE + path, json=body).status_code == 404
    assert (db.query(SetupGuide).count(), db.query(Area).count(), db.query(Role).count()) == (0, 0, 0)


def test_the_chat_is_not_kept(new, db):
    new.put(GUIDE, json={"version": 0, "draft": {"areas": [area()]}})
    guide = db.query(SetupGuide).one()
    guide.messages, guide.message_count = [{"role": "user", "text": "Hi"}], 1
    db.commit()
    worker.clean()
    db.expire_all()
    assert len(db.query(SetupGuide).one().messages) == 1
    db.query(SetupGuide).update({"updated_at": utcnow() - timedelta(days=8)})
    db.commit()
    worker.clean()
    db.expire_all()
    guide = db.query(SetupGuide).one()
    # The answers stay, to go on later
    assert (guide.messages, guide.message_count, len(guide.draft["areas"])) == ([], 1, 1)
    assert db.query(Company).count() == 1
