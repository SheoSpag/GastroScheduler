"""What only exists in PostgreSQL: the migrations and what happens when two requests coincide."""
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier, Event

import pytest
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import text

from app import worker
from app.auth.scope import lock_branch
from app.config import ROOT, settings
from app.crud import assistant as chat, guide as guides, schedule, shift as shifts
from app.db.migrate import BASELINE, MigrationError, migrate
from app.db.db import Base, SessionLocal, engine
from app.models import Account, Area, AssistantUsage, Branch, Company, Lock, Mail, ScheduleVersion, Shift
from app.schemas.guide import GuideDraft
from app.utils import clock
from services import assistant
from services.scheduler import solve_week
from tests.conftest import add_account, client_of, only_postgres
from tests.test_assistant import provider  # noqa: F401
from tests.test_schedule import MONDAY, URL, branch, shift  # noqa: F401

pytestmark = only_postgres
GENERATING = (409, {"error": "The schedule of this branch is being generated or published. Try again in a moment"})


def at_once(*requests):
    barrier = Barrier(len(requests))
    def run(request):
        barrier.wait()
        return request()
    with ThreadPoolExecutor(len(requests)) as pool:
        return sorted(response.status_code for response in pool.map(run, requests))


def test_the_migrations_make_the_tables_of_the_models():
    with engine.connect() as connection:
        context = MigrationContext.configure(connection, opts={"compare_server_default": True})
        assert compare_metadata(context, Base.metadata) == []


@pytest.fixture
def old_database():
    """A database made before there were migrations, with one manager. It is a schema that is never saved."""
    with engine.connect() as connection:
        connection.execute(text("CREATE SCHEMA old"))
        connection.execute(text("SET LOCAL search_path = old"))
        with Operations.context(MigrationContext.configure(connection)):
            ScriptDirectory(ROOT / "migrations").get_revision(BASELINE).module.upgrade()
        connection.execute(text("INSERT INTO company (name) VALUES ('Bar')"))
        connection.execute(text("INSERT INTO branch (address, company_id) VALUES ('Street 1', 1)"))
        connection.execute(text("INSERT INTO branch_managers (email, hashed_password, branch_id) VALUES ('Boss@Example.com', 'hash', 1)"))
        yield connection
        connection.rollback()

def test_an_old_database_is_updated_and_its_managers_are_disabled(old_database):
    for _ in range(2):  # the second time there is nothing to do
        migrate(old_database)
        row = old_database.execute(text("SELECT email, hashed_password, role, company_id, branch_id, is_active, is_verified, must_change_password FROM account")).one()
        assert tuple(row) == ("boss@example.com", "hash", "manager", 1, 1, False, False, True)
    assert compare_metadata(MigrationContext.configure(old_database), Base.metadata) == []

@pytest.mark.parametrize("change", [
    "ALTER TABLE employee ADD COLUMN phone varchar", "ALTER TABLE shift DROP CONSTRAINT shift_role_id_fkey", "DROP INDEX ix_branch_managers_email",
    "ALTER TABLE area ALTER COLUMN name DROP NOT NULL", "CREATE TABLE extra (id int)", "ALTER TYPE lockreason RENAME VALUE 'SICK' TO 'ILL'",
])
def test_an_unknown_database_is_not_touched(old_database, change):
    old_database.execute(text(change))
    with pytest.raises(MigrationError, match="Nothing was changed"):
        migrate(old_database)
    tables = set(old_database.execute(text("SELECT tablename FROM pg_tables WHERE schemaname IN ('old', 'gastro_baseline')")).scalars())
    assert "branch_managers" in tables and not tables & {"account", "alembic_version"}


def test_a_database_of_a_newer_version_is_only_used_when_going_back(old_database, monkeypatch):
    migrate(old_database)
    old_database.execute(text("UPDATE alembic_version SET version_num = '9999'"))
    with pytest.raises(MigrationError, match="newer version"):
        migrate(old_database)
    monkeypatch.setenv("ALLOW_NEWER_SCHEMA", "true")
    migrate(old_database)
    assert old_database.execute(text("SELECT version_num FROM alembic_version")).scalar() == "9999"


def test_the_database_rejects_impossible_accounts(branch, db):  # noqa: F811
    for values in ("'a@x.com', 'owner', 1, 1", "'a@x.com', 'manager', 1, NULL", "'a@x.com', 'admin', 1, NULL", "'A@x.com', 'owner', 1, NULL", "'a@x.com', 'manager', 2, 1", "'a@x.com', 'employee', 1, NULL"):
        db.execute(text("INSERT INTO company (id, name) VALUES (2, 'Other')"))
        with pytest.raises(Exception, match="account_(role|email)_check|account_branch_id_fkey"):
            db.execute(text(f"INSERT INTO account (created_at, hashed_password, email, role, company_id, branch_id) VALUES (now(), 'x', {values})"))
        db.rollback()


def test_two_shifts_at_once_for_the_same_employee(branch, db, monkeypatch):  # noqa: F811
    # Without the lock both would see no other shift, because each one validates before the other saves.
    validate, barrier = shifts.validate_shift, Barrier(2)
    def slow_validate(*args, **kwargs):
        validate(*args, **kwargs)
        try:
            barrier.wait(timeout=1)
        except Exception:
            pass
    monkeypatch.setattr(shifts, "validate_shift", slow_validate)

    assert at_once(*[lambda: branch.post("/shift/", json=shift())] * 2) == [201, 409]
    assert db.query(Shift).count() == 1


def test_the_same_thing_twice_at_once(branch, browser):  # noqa: F811
    lock = {"locked_date": MONDAY, "employee_id": 1}
    signup = {"company_name": "X", "email": "new@example.com", "password": "a long password"}
    manager = {"email": "boss@example.com", "branch_id": 1}
    branch.post("/role/", json={"name": "Waiter", "area_id": 1})
    for request in (
        lambda: branch.post("/lock/", json=lock), lambda: browser.post("/auth/signup", json=signup),
        lambda: branch.post("/manager/", json=manager), lambda: branch.post("/employee/1/role/2"),
    ):
        assert at_once(*[request] * 5) == [201] + [409] * 4


def test_no_session_survives_simultaneous_logouts(branch, db):  # noqa: F811
    at_once(*[lambda: branch.post("/auth/logout")] * 5)
    assert db.get(Account, 1).token_version >= 1
    assert branch.get("/auth/me").status_code == 401


def test_the_same_shifts_swapped_at_once_from_both_sides(branch, db):  # noqa: F811
    first = branch.post("/shift/", json=shift()).json()
    second = branch.post("/shift/", json=shift(employee_id=2, start="12:00:00")).json()
    for round_ in range(6):
        versions = first["version"] + round_, second["version"] + round_
        one = lambda: branch.post(f"/shift/{first['id']}/swap", json={"version": versions[0], "other_id": second["id"], "other_version": versions[1]})
        other = lambda: branch.post(f"/shift/{second['id']}/swap", json={"version": versions[1], "other_id": first["id"], "other_version": versions[0]})
        assert at_once(one, other, one, other) == [200, 409, 409, 409], round_
        people = {item.id: item.employee_id for item in db.query(Shift).populate_existing()}
        db.rollback()
        assert people == ({1: 1, 2: 2} if round_ % 2 else {1: 2, 2: 1})


def test_the_guide_confirmed_at_once(client, db):
    client.post("/branch/", json={"address": "Fake Street 123", "company_id": 1})
    complete = client.post("/branch/1/guide/preview", json={"draft": {}, "complete": True}).json()["draft"]
    save = lambda: client.put("/branch/1/guide", json={"version": 0, "draft": complete})
    assert at_once(*[save] * 4) == [200, 409, 409, 409]
    confirm = lambda: client.post("/branch/1/guide/apply", json={"version": 1, "draft": complete})
    assert at_once(*[confirm] * 4) == [200, 409, 409, 409]
    assert db.query(Area).count() == len(complete["areas"])


def test_the_assistant_cannot_be_made_to_spend_more_at_once(client, db, provider, monkeypatch):  # noqa: F811
    """Many tabs of the same company, when there is only room for two answers."""
    for number in range(8):
        client.post("/branch/", json={"address": f"Fake Street {number}", "company_id": 1})
    client.post("/branch/1/guide/messages", json={"version": 0, "text": "Hola"})
    highest = assistant.highest_cost([{"text": "Hola"}], chat.state_of(GuideDraft(), guides.existing(db, db.get(Branch, 2)), db.get(Company, 1), 39))
    db.commit()
    monkeypatch.setattr(settings, "assistant_company_limit", db.query(AssistantUsage).one().cost + highest * 2)
    db.commit()
    thinking, most = [], []
    def think():
        thinking.append(1)
        most.append(len(thinking))
        time.sleep(1)
        thinking.pop()
    provider.during = think
    statuses = at_once(*[lambda number=number: client.post(f"/branch/{number}/guide/messages", json={"version": 0, "text": "Hola"}) for number in range(2, 9)])
    # As soon as one ends, what it did not use is free for another
    assert set(statuses) == {200, 409} and max(most) <= 2
    # The same one twice: the second answer does not replace the first
    monkeypatch.setattr(settings, "assistant_company_limit", 10_000_000)
    version = client.get("/branch/1/guide").json()["version"]
    assert at_once(*[lambda: client.post("/branch/1/guide/messages", json={"version": version, "text": "Hola"})] * 2) == [200, 409]


def test_the_same_days_blocked_at_once(branch, db):  # noqa: F811
    days = [f"2027-01-{day:02}" for day in range(4, 14)]
    def block(reason, people):
        return branch.put("/branch/1/absences", json={"days": [{"employee_id": person, "date": day, "absence": {"lock_reason": reason}} for person in people for day in days]})
    assert at_once(lambda: block("vacation", (1, 2)), lambda: block("wish", (2, 1)), lambda: block("sick", (3, 2)), lambda: block("wish", (1,)))[0] == 200
    saved = db.query(Lock).all()
    # Whole operations, never a part of one
    by_reason = {(lock.employee_id, lock.lock_reason.value) for lock in saved}
    assert len(saved) == len(days) * len(by_reason) and len({person for person, _ in by_reason}) == len(by_reason)


def test_a_shift_and_an_absence_at_once(branch, db):  # noqa: F811
    for number in range(4, 14):
        day = f"2027-01-{number:02}"
        statuses = at_once(
            lambda: branch.put("/branch/1/absences", json={"days": [{"employee_id": 1, "date": day, "absence": {"lock_reason": "sick"}}]}),
            lambda: branch.post("/shift/", json=shift(day=day)),
        )
        assert statuses in ([200, 409], [201, 409]), day


def test_while_a_schedule_is_being_generated(branch, monkeypatch):  # noqa: F811
    branch.post("/branch/", json={"address": "Street 2", "company_id": 1})
    branch.post("/shift/", json=shift(day="2027-02-01"))
    branch.post("/shift/", json=shift(day="2027-02-02", employee_id=2))
    started, finish = Event(), Event()
    def slow_solve(*args):
        started.set()
        assert finish.wait(20)
        return solve_week(*args)
    monkeypatch.setattr(schedule, "solve_week", slow_solve)

    with ThreadPoolExecutor(1) as pool:
        generation = pool.submit(branch.post, URL, json={"week_start": MONDAY})
        try:
            assert started.wait(20)
            # What the generator has read cannot change, and nobody waits to find out
            for method, url, body in (
                ("POST", URL, {"week_start": "2027-01-11"}), ("POST", "/shift/", shift()), ("PATCH", "/shift/1", {}), ("DELETE", "/shift/1", None),
                ("POST", "/lock/", {"locked_date": MONDAY, "employee_id": 1}), ("DELETE", "/employee/1", None), ("PATCH", "/employee/1", {"monthly_hours": 1}),
                ("POST", "/shift/1/swap", {"version": 1, "other_id": 2, "other_version": 1}), ("DELETE", "/employee/1/role/1", None), ("PUT", "/branch/1/absences", {"days": [{"employee_id": 1, "date": MONDAY}]}), ("PATCH", "/area/1", {"minimum_staff": 2}), ("DELETE", "/area/1", None), ("DELETE", "/role/1", None),
                ("PATCH", "/branch/1/settings/1", {"is_closed": True}), ("DELETE", "/branch/1", None), ("PATCH", "/branch/1", {"address": "New street"}),
            ):
                response = branch.request(method, url, json=body)
                assert (response.status_code, response.json()) == GENERATING, (method, url)
            # Everything else works: reading, adding, and the other branches
            for url in ("/branch/", "/branch/1", "/branch/1/employees", "/branch/1/settings/", "/shift/", "/health"):
                assert branch.get(url).status_code == 200
            assert branch.post("/employee/", json={"name": "New", "monthly_hours": 100, "branch_id": 1}).status_code == 201
            assert branch.post("/manager/", json={"email": "boss@example.com", "branch_id": 1}).status_code == 201
            assert branch.patch("/branch/2", json={"address": "New street"}).status_code == 200
        finally:
            finish.set()
        assert generation.result().status_code == 201
    assert branch.post("/shift/", json=shift(day="2027-01-12")).status_code == 201


def test_a_lock_that_takes_too_long_is_not_an_internal_error(branch):  # noqa: F811
    with SessionLocal() as other:
        lock_branch(other, 1)
        other.execute(text("SELECT id FROM area WHERE id = 1 FOR UPDATE"))
        response = branch.patch("/area/1", json={"name": "New"})
    assert (response.status_code, response.json()) == (409, {"error": "Someone else has just changed this. Reload and try again"})


def test_changing_something_while_it_is_deleted(client):
    client.post("/branch/", json={"address": "Street 1", "company_id": 1})
    for round_ in range(8):
        area = client.post("/area/", json={"name": "Bar", "opening_time": "10:00", "closing_time": "18:00", "minimum_staff": 1, "maximum_staff": 2, "branch_id": 1}).json()
        url = f"/area/{area['id']}"
        statuses = at_once(*[lambda n=n: client.patch(url, json={"name": f"Bar {n}"}) for n in range(4)], lambda: client.delete(url))
        assert set(statuses) <= {200, 404, 409}, round_


def test_publishing_the_same_week_twice_at_once(branch, db):  # noqa: F811
    branch.post("/shift/", json=shift())
    revision = branch.get(f"/branch/1/schedule/{MONDAY}").json()["revision"]
    publish = lambda: branch.post(f"/branch/1/schedule/{MONDAY}/publish", json={"revision": revision})
    # One is published. The others find the branch taken, or nothing new
    assert at_once(*[publish] * 5) == [201, 409, 409, 409, 409]
    assert db.query(ScheduleVersion).count() == 1


def test_editing_while_publishing_is_never_lost_nor_published_unseen(branch, db):  # noqa: F811
    branch.post("/shift/", json=shift())
    for number in range(8):
        week = branch.get(f"/branch/1/schedule/{MONDAY}").json()
        end = f"{MONDAY}T{15 + number % 2}:{'30' if number % 4 > 1 else '00'}:00"
        at_once(
            lambda: branch.post(f"/branch/1/schedule/{MONDAY}/publish", json={"revision": week["revision"]}),
            lambda: branch.patch("/shift/1", json={"end_date_time": end}),
        )
        current = db.query(ScheduleVersion).filter(ScheduleVersion.is_current).populate_existing().one_or_none()
        after = branch.get(f"/branch/1/schedule/{MONDAY}").json()
        # What is published is what was reviewed or an older version, and any difference is still shown
        saved = db.get(Shift, 1, populate_existing=True)
        published = current and current.shifts[0].end_date_time
        assert bool(after["changes"]) == (published != saved.end_date_time)
        db.rollback()


def test_a_link_opened_twice_at_once(branch, browser):  # noqa: F811
    token = branch.post("/employee/1/invite", json={}).json()["link"].split("token=")[1]
    accept = lambda: browser.post("/auth/accept-invitation", json={"token": token, "password": "a long password"})
    assert at_once(*[accept] * 4) == [200, 400, 400, 400]


def test_two_workers_do_not_send_the_same_email(branch, db, monkeypatch):  # noqa: F811
    db.add_all([Mail(kind="password_changed", data={}, account_id=1) for _ in range(30)])
    db.commit()
    sent = []
    monkeypatch.setattr(worker, "send", lambda *args: sent.append(args))
    with ThreadPoolExecutor(4) as pool:
        for future in [pool.submit(worker.deliver_pending) for _ in range(4)]:
            future.result()
    assert len(sent) == 30


# What a branch has in 0003, to compare it before and after the migrations that came later.
WRITTEN_IN_0003 = """
INSERT INTO company (name) VALUES ('Bar');
INSERT INTO branch (address, company_id) VALUES ('Street 1', 1);
INSERT INTO day_setting (week_day, opening, closing, is_closed, branch_id) SELECT day, '10:00', '02:00', day = 0, 1 FROM generate_series(0, 6) AS day;
INSERT INTO area (name, opening_time, closing_time, minimum_staff, maximum_staff, branch_id) VALUES ('Pasta', '10:00', '22:00', 1, 3, 1), ('Bar', '00:00', '00:00', 0, 2, 1);
INSERT INTO area_peak (week_day, start_time, end_time, minimum_staff, area_id) VALUES (4, '19:00', '22:00', 3, 1);
INSERT INTO role (name, area_id) VALUES ('Cook', 1), ('Waiter', 2);
INSERT INTO employee (name, hourly_wage, monthly_hours, branch_id) VALUES ('Ana', 14.5, 160, 1), ('Luis', NULL, 80, 1);
INSERT INTO employee_role (employee_id, role_id) VALUES (1, 1), (1, 2), (2, 2);
INSERT INTO lock (locked_date, lock_reason, note, employee_id) VALUES ('2026-01-05', 'WISH', 'party', 1);
INSERT INTO shift (start_date_time, end_date_time, date, is_pinned, role_id, employee_id) VALUES ('2026-01-06 10:00', '2026-01-06 18:00', '2026-01-06', true, 1, 1);
"""


def test_the_migrations_after_0003_keep_the_data(branch, db):  # noqa: F811
    """In a schema of its own: forward, back and forward again, and what was written in 0003 is always the same."""
    from alembic import command
    from alembic.config import Config
    with engine.connect() as connection:
        connection.execute(text("CREATE SCHEMA round_trip"))
        connection.execute(text("SET LOCAL search_path = round_trip"))
        config = Config(ROOT / "alembic.ini")
        config.attributes["connection"] = connection
        command.upgrade(config, "0003")
        connection.execute(text(WRITTEN_IN_0003))
        columns = {}
        for table, column in connection.execute(text("SELECT table_name, column_name FROM information_schema.columns WHERE table_schema = 'round_trip' AND table_name <> 'alembic_version'")):
            columns.setdefault(table, []).append(f'"{column}"')
        written = lambda: {table: sorted(map(repr, connection.execute(text(f'SELECT {", ".join(names)} FROM "{table}"')))) for table, names in columns.items()}

        before = written()
        assert all(before[table] for table in ("company", "branch", "day_setting", "area", "area_peak", "role", "employee", "employee_role", "lock", "shift"))
        for step in (lambda: command.upgrade(config, "head"), lambda: command.downgrade(config, "0003"), lambda: command.upgrade(config, "head")):
            step()
            assert written() == before
        assert compare_metadata(MigrationContext.configure(connection), Base.metadata) == []
        connection.rollback()


def test_going_back_and_forward_one_version(branch, db):  # noqa: F811
    """In a schema of its own. What existed before is the same afterwards."""
    from alembic import command
    from alembic.config import Config
    with engine.connect() as connection:
        connection.execute(text("CREATE SCHEMA round_trip"))
        connection.execute(text("SET LOCAL search_path = round_trip"))
        config = Config(ROOT / "alembic.ini")
        config.attributes["connection"] = connection
        command.upgrade(config, "0002")
        connection.execute(text("INSERT INTO company (name) VALUES ('Bar')"))
        connection.execute(text("INSERT INTO account (email, hashed_password, role, company_id, is_verified) VALUES ('a@b.com', 'x', 'owner', 1, true)"))
        command.upgrade(config, "head")
        assert connection.execute(text("SELECT time_zone, currency, max_shift_minutes FROM company")).one() == ("America/Argentina/Buenos_Aires", "ARS", 480)
        command.downgrade(config, "0002")
        assert connection.execute(text("SELECT email FROM account")).scalar() == "a@b.com"
        command.upgrade(config, "head")
        assert compare_metadata(MigrationContext.configure(connection), Base.metadata) == []
        connection.rollback()


def test_two_taps_start_working_once(branch, db):  # noqa: F811
    branch.put("/branch/1/clock", json={"enabled": True, "networks": [branch.get("/branch/1/clock").json()["your_network"]]})
    portal = client_of(add_account(db, "ana@example.com", 1, role="employee", employee_id=1))
    start = lambda: portal.post("/me/clock/start", json={})
    assert at_once(start, start, start) == [200, 409, 409]
    end = lambda: portal.post("/me/clock/end", json={})
    assert at_once(end, end) == [200, 409]
    day = clock.today(db.get(Company, 1))
    around = {"from": (day - timedelta(days=1)).isoformat(), "to": (day + timedelta(days=1)).isoformat()}
    assert [entry["is_running"] for entry in portal.get("/me/time", params=around).json()] == [False]

def test_only_one_person_gets_a_shift(branch, db):  # noqa: F811
    """Two managers confirm somebody else at the same time."""
    branch.post("/shift/", json=shift())
    week = f"/branch/1/schedule/{MONDAY}"
    branch.post(f"{week}/publish", json={"revision": branch.get(week).json()["revision"]})
    ask = lambda: branch.post("/shift/1/cover", json={"version": 1, "is_sick": True, "employee_ids": [2, 3]})
    assert at_once(ask, ask) == [201, 409]
    assert at_once(*(lambda number=number: branch.post("/cover/1/confirm", json={"employee_id": number}) for number in (2, 3))) == [200, 409]
    assert db.query(ScheduleVersion).filter(ScheduleVersion.is_current).count() == 1
    assert db.get(Shift, 1).employee_id in (2, 3)
