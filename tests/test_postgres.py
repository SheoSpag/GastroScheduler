"""What only exists in PostgreSQL: the migrations and what happens when two requests coincide."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event

import pytest
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import text

from app.auth.scope import lock_branch
from app.config import ROOT
from app.crud import schedule, shift as shifts
from app.db.migrate import BASELINE, MigrationError, migrate
from app.db.db import Base, SessionLocal, engine
from app.models import Account, Shift
from services.scheduler import solve_week
from tests.conftest import only_postgres
from tests.test_schedule import MONDAY, URL, branch, shift  # noqa: F401

pytestmark = only_postgres
GENERATING = (409, {"error": "A schedule is already being generated for this branch"})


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


def test_the_database_rejects_impossible_accounts(branch, db):  # noqa: F811
    for values in ("'a@x.com', 'owner', 1, 1", "'a@x.com', 'manager', 1, NULL", "'a@x.com', 'admin', 1, NULL", "'A@x.com', 'owner', 1, NULL", "'a@x.com', 'manager', 2, 1"):
        db.execute(text("INSERT INTO company (id, name) VALUES (2, 'Other')"))
        with pytest.raises(Exception, match="account_(role|email)_check|account_branch_id_fkey"):
            db.execute(text(f"INSERT INTO account (hashed_password, email, role, company_id, branch_id) VALUES ('x', {values})"))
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


def test_while_a_schedule_is_being_generated(branch, monkeypatch):  # noqa: F811
    branch.post("/branch/", json={"address": "Street 2", "company_id": 1})
    branch.post("/shift/", json=shift(day="2027-02-01"))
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
                ("DELETE", "/employee/1/role/1", None), ("PATCH", "/area/1", {"minimum_staff": 2}), ("DELETE", "/area/1", None), ("DELETE", "/role/1", None),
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
