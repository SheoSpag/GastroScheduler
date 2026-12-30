"""
By default the tests use SQLite, in a temporary folder. With TEST_DATABASE_URL they use that PostgreSQL
database, with the tables made by the migrations; everything it has is deleted.
"""
import os
import shutil
import tempfile
from datetime import date, datetime, timezone

import bcrypt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, text
from sqlalchemy.engine import make_url

POSTGRES_URL = os.environ.get("TEST_DATABASE_URL", "")
if POSTGRES_URL and "test" not in (make_url(POSTGRES_URL).database or ""):
    pytest.exit("The name of the database in TEST_DATABASE_URL must contain 'test', because it is emptied", returncode=2)

folder = tempfile.mkdtemp(prefix="gastro_tests_")

# Every setting, so that nothing comes from .env. It must be done before importing the application.
os.environ.update({
    "APP_ENV": "development",
    "PUBLIC_BASE_URL": "http://testserver",
    "ALLOW_SIGNUP": "true",
    "DATABASE_URL": POSTGRES_URL or "sqlite:///" + os.path.join(folder, "test.sqlite3").replace("\\", "/"),
    "SECRET_KEY": "only-for-the-tests-0123456789abcdef",
    "SESSION_MINUTES": "60",
    "EMAIL_VERIFICATION_TOKEN_EXPIRE_MINUTES": "60",
    "MAILEROO_API_KEY": "",
    "SENDER_EMAIL": "",
    "TRUSTED_PROXIES": "",
    "MAIL_PROVIDER": "",
    "OPS_EMAIL": "",
    "TRIAL_DAYS": "0",
    "RUN_WORKER": "false",
    "JSON_LOGS": "false",
    "EMPLOYEE_SESSION_DAYS": "30",
    "ANTHROPIC_API_KEY": "",
    "ASSISTANT_MODEL": "",
    "ASSISTANT_COMPANY_LIMIT_USD": "",
    "ASSISTANT_TOTAL_LIMIT_USD": "",
})

import requests

from app import worker
from app.auth.jwt_auth import create_access_token
from app.auth.rate_limit import limiter
from app.config import settings
from app.db import migrate
from app.db.db import Base, SessionLocal, engine
from app.models import Account, Company
from app.models.account import MANAGER, OWNER
from app.utils import clock
from main import app

# The weeks of the tests are written: for the companies it is always just before the first one of 2027.
TODAY = date(2026, 12, 30)

class FixedClock(datetime):
    @classmethod
    def now(cls, tz=None):
        return datetime.now(tz) if tz is timezone.utc else datetime(TODAY.year, TODAY.month, TODAY.day, 12, tzinfo=tz)

clock.datetime = FixedClock

PASSWORD = "correct horse battery"
PASSWORD_HASH = bcrypt.hashpw(PASSWORD.encode(), bcrypt.gensalt(4)).decode()  # the cheapest one, so the tests are fast

only_postgres = pytest.mark.skipif(not POSTGRES_URL, reason="SQLite has no row locks")

if POSTGRES_URL:
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    if migrate.main() != 0:
        pytest.exit("The test database could not be migrated", returncode=2)
else:
    @event.listens_for(engine, "connect")
    def check_foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys = ON")

    Base.metadata.create_all(engine)


def pytest_unconfigure():
    engine.dispose()
    shutil.rmtree(folder, ignore_errors=True)


def add_account(db, email, company_id, branch_id=None, **values):
    account = Account(
        email=email, company_id=company_id, branch_id=branch_id,
        **{"role": MANAGER if branch_id else OWNER, "hashed_password": PASSWORD_HASH, "is_verified": True, **values},
    )
    db.add(account)
    db.commit()
    return account

def client_of(account):
    """An API client that is already logged in."""
    return TestClient(app, headers={"Authorization": f"Bearer {create_access_token(account)}"})


@pytest.fixture(autouse=True)
def clean_db():
    limiter.clear()
    with engine.begin() as connection:
        for table in reversed(Base.metadata.sorted_tables):
            connection.execute(table.delete())
        if POSTGRES_URL:
            # The same as TRUNCATE … RESTART IDENTITY, that is much slower because it creates every file again.
            connection.execute(text("SELECT setval(format('%I.%I', schemaname, sequencename)::regclass, 1, false) FROM pg_sequences WHERE schemaname = 'public'"))

@pytest.fixture
def db(clean_db):
    with SessionLocal() as session:
        yield session

@pytest.fixture
def client(db):
    """The owner of the company 1."""
    db.add(Company(name="Test Company"))
    db.commit()
    return client_of(add_account(db, "owner@example.com", company_id=1))

@pytest.fixture
def other_company(client, db):
    """The owner of the company 2."""
    db.add(Company(name="Other Company"))
    db.commit()
    return client_of(add_account(db, "other@example.com", company_id=2))

@pytest.fixture
def emails(monkeypatch):
    """With a mail provider. Has what it was asked to send, which happens as soon as it is saved."""
    monkeypatch.setattr(settings, "maileroo_api_key", "key")
    monkeypatch.setattr(settings, "sender_email", "no-reply@example.com")
    monkeypatch.setattr(worker, "wake", worker.deliver_pending)
    sent = []
    def post(url, **options):
        sent.append(options)
        response = requests.Response()
        response.status_code = 200
        return response
    monkeypatch.setattr(requests, "post", post)
    return sent

def token_in(email):
    return email["data"]["plain"].split("token=")[1].split()[0]

@pytest.fixture
def browser(db):
    """A browser on our page, without a session. It keeps the cookies."""
    return TestClient(app, headers={"X-Requested-With": "GastroScheduler", "Origin": "http://testserver"})
