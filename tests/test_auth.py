import json
from base64 import urlsafe_b64encode
from datetime import datetime, timedelta, timezone

import bcrypt
import pytest
import requests
from fastapi.testclient import TestClient
import jwt

from app.auth import security
from app.auth.jwt_auth import create_access_token, create_email_verification_token
from app.config import settings
from app.models import Account, Company
from main import app
from tests.conftest import PASSWORD, add_account, client_of, token_in

NEW_PASSWORD = "another long password"
SIGNUP = {"company_name": " La Esquina ", "email": "Ana@Example.com", "password": PASSWORD}


@pytest.fixture
def owner(db):
    db.add(Company(name="Test Company"))
    db.commit()
    return add_account(db, "owner@example.com", company_id=1)

def log_in(client, email="owner@example.com", password=PASSWORD):
    return client.post("/auth/login", json={"email": email, "password": password})



def test_signup_creates_the_company_and_logs_in(browser, db):
    response = browser.post("/auth/signup", json=SIGNUP)

    assert response.status_code == 201
    me = {
        "id": 1, "email": "ana@example.com", "role": "owner", "company": {"id": 1, "name": "La Esquina"},
        "branch_id": None, "must_change_password": False, "is_verified": False,
        "employee_id": None, "employee_name": None, "clock_enabled": False, "language": "es", "email_notifications": True, "tour_pending": False,
        "settings": {
            "time_zone": "Europe/Berlin", "currency": "EUR", "min_shift_minutes": 240, "max_shift_minutes": 480, "min_rest_minutes": 660,
            "max_days_per_week": 6, "max_week_minutes": 2880, "notice_days": 4, "breaks_paid": True, "retention_months": None,
            "subscription": "none", "paid_until": None,
        },
        "time_zone": "Europe/Berlin",
    }
    assert response.json() == {"account": me, "verification_required": False}
    cookie = response.headers["set-cookie"].lower()
    assert cookie.startswith("gs_session=") and "httponly" in cookie and "samesite=lax" in cookie and "path=/" in cookie and "secure" not in cookie
    assert browser.get("/auth/me").json() == me
    assert browser.post("/branch/", json={"address": "Street 1", "company_id": 1}).status_code == 201
    assert db.get(Account, 1).hashed_password.startswith("$2b$12$")

    response = browser.post("/auth/signup", json={**SIGNUP, "email": "ANA@example.com"})
    assert (response.status_code, response.json()) == (409, {"error": "Email already registered"})
    assert db.query(Company).count() == 1


@pytest.mark.parametrize("field, value", [
    ("password", "eleven char"), ("password", "ñ" * 37), ("password", "x" * 12), ("password", "Password1234"), ("email", "nobody"), ("company_name", "  "), ("company_name", "x" * 121), ("company_name", "a\u0000b"),
])
def test_signup_validates_without_repeating_what_it_received(browser, field, value):
    response = browser.post("/auth/signup", json={**SIGNUP, field: value})
    assert response.status_code == 422
    [detail] = response.json()["detail"]
    assert detail["loc"] == ["body", field]
    assert detail.keys() <= {"loc", "msg", "type", "ctx"}
    assert "eleven char" not in response.text and "ññ" not in response.text


def test_password_limits_are_inclusive(browser):
    assert browser.post("/auth/signup", json={**SIGNUP, "password": "abcde" + "x" * 7}).status_code == 201
    longest = "ñandú" + "ñ" * 31 + "abc"  # 72 bytes
    assert len(longest.encode()) == 72
    assert browser.post("/auth/signup", json={**SIGNUP, "email": "b@example.com", "password": longest}).status_code == 201
    assert log_in(browser, "b@example.com", longest).status_code == 200
    assert log_in(browser, "b@example.com", longest + "x").status_code == 401


def test_signup_can_be_disabled(browser, monkeypatch):
    assert browser.get("/auth/config").json() == {"signup_enabled": True, "email_verification": False, "support_email": None, "push_key": None, "links": {}}
    monkeypatch.setattr(settings, "allow_signup", False)
    assert browser.get("/auth/config").json()["signup_enabled"] is False
    response = browser.post("/auth/signup", json=SIGNUP)
    assert (response.status_code, response.json()) == (403, {"error": "Sign-up is disabled"})


def test_login_does_not_tell_which_emails_exist(browser, owner):
    unknown, wrong = log_in(browser, "nobody@example.com"), log_in(browser, password="wrong password")
    assert unknown.status_code == wrong.status_code == 401
    assert unknown.json() == wrong.json() == {"error": "Incorrect email or password"}
    assert "set-cookie" not in wrong.headers

def test_an_unknown_email_takes_as_long_as_a_known_one(monkeypatch):
    checked = []
    monkeypatch.setattr(bcrypt, "checkpw", lambda password, hashed: checked.append(hashed) or True)
    assert security.verify_password(PASSWORD, None) is False
    assert checked[0].startswith(b"$2b$12$")


def test_login_and_token(browser, owner):
    assert log_in(browser, " OWNER@example.com ".strip()).json()["email"] == "owner@example.com"
    assert browser.get("/branch/").status_code == 204

    anonymous = TestClient(app)
    response = anonymous.post("/auth/token", data={"username": "Owner@Example.com", "password": PASSWORD})
    assert response.json()["token_type"] == "bearer"
    assert "set-cookie" not in response.headers
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    assert anonymous.get("/auth/me", headers=headers).json()["id"] == owner.id
    # It does not need the header against CSRF, because the cookie is not used
    assert anonymous.post("/branch/", json={"address": "Street 1", "company_id": 1}, headers=headers).status_code == 201

    for username in ("owner@example.com", "nobody", "a\u0000@example.com", "x" * 100_000):
        response = anonymous.post("/auth/token", data={"username": username, "password": "wrong password"})
        assert (response.status_code, response.json()) == (401, {"error": "Incorrect email or password"})


@pytest.mark.parametrize("values, message", [({"is_active": False}, "This account is disabled"), ({"is_verified": False}, "Email not verified")])
def test_accounts_that_cannot_log_in(browser, owner, db, emails, values, message):
    add_account(db, "manager@example.com", 1, **values)
    assert log_in(browser, "manager@example.com", "wrong password").status_code == 401
    for response in (log_in(browser, "manager@example.com"), browser.post("/auth/token", data={"username": "manager@example.com", "password": PASSWORD})):
        assert (response.status_code, response.json()) == (403, {"error": message})
        assert "set-cookie" not in response.headers


def test_old_password_hashes_are_still_valid(browser, owner, db):
    # Made by passlib, which was used before
    owner.hashed_password = "$2b$12$TxwyZmJ6.HBBbGX.wNmGbOeVQzJO9cy7/aaZnZU2DpXATIuH4mLxe"
    db.commit()
    assert log_in(browser, password="password1234").status_code == 200


def tokens_that_are_not_valid(owner):
    now = datetime.now(timezone.utc)
    good = {"sub": str(owner.id), "purpose": "access", "version": 0, "exp": now + timedelta(minutes=5)}
    def sign(claims, key=settings.secret_key, algorithm="HS256"):
        return jwt.encode(claims, key, algorithm=algorithm)
    assert client_of(owner).get("/auth/me", headers={"Authorization": f"Bearer {sign(good)}"}).status_code == 200
    header, payload, _ = sign(good).split(".")
    unsigned = urlsafe_b64encode(json.dumps({"alg": "none", "typ": "JWT"}).encode()).decode().rstrip("=")
    return {
        "empty": "", "garbage": "garbage",
        "other key": sign(good, "another key"),
        "other algorithm": sign(good, algorithm="HS512"),
        "unsigned": f"{unsigned}.{payload}.",
        "expired": sign({**good, "exp": now - timedelta(seconds=1)}),
        "eternal": sign({key: value for key, value in good.items() if key != "exp"}),
        "old version": sign({**good, "version": -1}),
        "without version": sign({key: value for key, value in good.items() if key != "version"}),
        "without purpose": sign({key: value for key, value in good.items() if key != "purpose"}),
        "old format": sign({"sub": owner.email, "exp": good["exp"]}),
        "to verify the email": create_email_verification_token(owner),
        "unknown account": sign({**good, "sub": "999"}),
    }

def test_invalid_sessions(owner):
    for name, token in tokens_that_are_not_valid(owner).items():
        with TestClient(app, cookies={"gs_session": token}) as client:
            response = client.get("/auth/me")
            assert (response.status_code, response.json()) == (401, {"error": "Not authenticated"}), name
        assert TestClient(app).get("/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401, name

def test_an_access_token_does_not_verify_the_email(browser, owner):
    assert browser.post("/auth/verify", json={"token": create_access_token(owner), "password": PASSWORD}).status_code == 400


def test_with_a_bearer_header_the_cookie_does_not_count(browser, owner):
    log_in(browser)
    for header in ("Bearer wrong", "bearer wrong", "Bearer", "Bearer "):
        assert browser.get("/auth/me", headers={"Authorization": header}).status_code == 401, header
    assert browser.get("/auth/me", headers={"Authorization": "Basic abc"}).status_code == 200


def test_logout_ends_every_session(browser, owner):
    token = log_in(browser).cookies["gs_session"]
    other = client_of(owner)
    assert other.get("/auth/me").status_code == 200

    response = browser.post("/auth/logout")

    assert response.status_code == 204
    assert 'gs_session=""' in response.headers["set-cookie"]
    assert browser.get("/auth/me").status_code == 401
    assert other.get("/auth/me").status_code == 401
    assert TestClient(app, cookies={"gs_session": token}).get("/auth/me").status_code == 401
    assert log_in(browser).status_code == 200


def test_change_password(browser, owner):
    log_in(browser)
    other = client_of(owner)
    def change(current, new):
        return browser.post("/auth/change-password", json={"current_password": current, "new_password": new})

    response = change("wrong password", NEW_PASSWORD)
    assert (response.status_code, response.json()) == (400, {"error": "The current password is not correct"})
    response = change(PASSWORD, PASSWORD)
    assert (response.status_code, response.json()) == (400, {"error": "The new password must be different"})
    assert change(PASSWORD, "short").status_code == 422
    assert other.get("/auth/me").status_code == 200

    response = change(PASSWORD, NEW_PASSWORD)
    assert response.status_code == 200
    assert response.json()["must_change_password"] is False
    assert browser.get("/auth/me").status_code == 200
    assert other.get("/auth/me").status_code == 401
    assert log_in(browser).status_code == 401
    assert log_in(browser, password=NEW_PASSWORD).status_code == 200


def test_guessing_the_current_password_is_limited(browser, owner):
    log_in(browser)
    wrong = {"current_password": "wrong password", "new_password": NEW_PASSWORD}
    assert {browser.post("/auth/change-password", json=wrong).status_code for _ in range(10)} == {400}
    assert browser.post("/auth/change-password", json={**wrong, "current_password": PASSWORD}).status_code == 429


def test_verification_by_email(browser, db, emails):
    response = browser.post("/auth/signup", json={**SIGNUP, "email": "o'ana@example.com"})
    assert response.json()["verification_required"] is True
    assert "set-cookie" not in response.headers
    assert browser.get("/auth/config").json()["email_verification"] is True

    [email] = emails
    assert email["data"]["to"] == "o'ana@example.com"
    assert email["timeout"] and email["headers"] == {"X-API-Key": "key"}
    assert "http://testserver/#/verificar?token=" in email["data"]["plain"]
    assert f'href="http://testserver/#/verificar?token={token_in(email)}"' in email["data"]["html"]

    assert log_in(browser, "o'ana@example.com").json() == {"error": "Email not verified"}
    # Whoever opens the link must also know the password: someone else may have signed up with that address
    response = browser.post("/auth/verify", json={"token": token_in(email), "password": "wrong password"})
    assert (response.status_code, response.json()) == (400, {"error": "The current password is not correct"})
    assert log_in(browser, "o'ana@example.com").status_code == 403
    for _ in range(2):  # opening the link twice is not an error
        response = browser.post("/auth/verify", json={"token": token_in(email), "password": PASSWORD})
        assert (response.status_code, response.json()) == (200, {"email": "o'ana@example.com"})
    assert log_in(browser, "o'ana@example.com").json()["is_verified"] is True


def test_managers_are_not_a_way_of_flooding_a_mailbox(client, emails):
    client.post("/branch/", json={"address": "Street 1", "company_id": 1})
    statuses = []
    for _ in range(4):
        response = client.post("/manager/", json={"email": "victim@example.com", "branch_id": 1})
        statuses.append(response.status_code)
        if response.status_code == 201:
            client.delete(f"/manager/{response.json()['manager']['id']}")
    assert statuses == [201, 201, 201, 429]
    assert len(emails) == 3


@pytest.mark.parametrize("path, body", [
    ("/auth/login", {"email": "a@example.com", "password": "\ud800"}),
    ("/auth/signup", {"company_name": "Bar", "email": "a@example.com", "password": "\ud800" * 12}),
    ("/auth/signup", {"company_name": "\ud800", "email": "a@example.com", "password": PASSWORD}),
    ("/auth/verify", {"token": "\ud800", "password": PASSWORD}),
])
def test_text_that_is_not_text(browser, path, body):
    response = browser.post(path, content=json.dumps(body), headers={"Content-Type": "application/json"})
    assert response.status_code == 422


def test_resend_verification(browser, db, owner, emails):
    add_account(db, "pending@example.com", 1, is_verified=False)
    def resend(email):
        response = browser.post("/auth/resend-verification", json={"email": email})
        assert (response.status_code, response.json()) == (202, {})

    resend("nobody@example.com")
    resend("owner@example.com")  # already verified
    assert emails == []
    for _ in range(5):
        resend("Pending@example.com")
    # Nobody's inbox can be flooded, and it is not told
    assert [email["data"]["to"] for email in emails] == ["pending@example.com"] * 3
    assert browser.post("/auth/verify", json={"token": token_in(emails[-1]), "password": PASSWORD}).status_code == 200


@pytest.mark.parametrize("failure", [requests.ConnectTimeout("to ana@example.com token=abc"), 500])
def test_an_email_that_fails_is_only_logged(browser, emails, monkeypatch, caplog, failure):
    def post(url, **options):
        if isinstance(failure, Exception):
            raise failure
        response = requests.Response()
        response.status_code = failure
        return response
    monkeypatch.setattr(requests, "post", post)
    assert browser.post("/auth/signup", json=SIGNUP).status_code == 201
    assert "was not sent" in caplog.text
    assert "ana@" not in caplog.text and "token" not in caplog.text
