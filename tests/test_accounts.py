"""Recovering the password, changing the email and the access of employees."""
from datetime import date, timedelta

import pytest

from app.config import settings
from app.auth.jwt_auth import create_invitation_token, create_reset_token
from app.models import Account, AuditEntry, Company, Mail
from tests.conftest import PASSWORD, add_account, client_of, token_in
from tests.test_schedule import branch  # noqa: F401

NEW_PASSWORD = "another long password"
BAD_LINK = (400, {"error": "Invalid or expired token"})


def log_in(client, email, password=PASSWORD):
    return client.post("/auth/login", json={"email": email, "password": password})

def answer(response):
    return response.status_code, response.json()

@pytest.fixture
def owner(db):
    db.add(Company(name="Test Company"))
    db.commit()
    return add_account(db, "owner@example.com", company_id=1)


def test_recovering_a_password(browser, db, owner, emails):
    session = client_of(owner)
    assert answer(browser.post("/auth/forgot-password", json={"email": " Owner@Example.com"})) == (202, {})
    assert session.get("/auth/me").status_code == 200  # asking changes nothing: anyone can do it
    [email] = emails
    assert "/#/nueva-clave?token=" in email["data"]["plain"] and email["data"]["to"] == "owner@example.com"
    token = token_in(email)

    assert browser.post("/auth/reset-password", json={"token": token, "password": "short"}).status_code == 422
    assert browser.post("/auth/reset-password", json={"token": token, "password": NEW_PASSWORD}).status_code == 204
    assert session.get("/auth/me").status_code == 401
    assert log_in(browser, "owner@example.com").status_code == 401
    assert log_in(browser, "owner@example.com", NEW_PASSWORD).status_code == 200
    # Only once, and the owner hears about it
    assert answer(browser.post("/auth/reset-password", json={"token": token, "password": PASSWORD})) == BAD_LINK
    assert emails[-1]["data"]["subject"] == "Cambió la contraseña de tu cuenta"
    # No link to the account is left in the database
    db.expire_all()
    assert {(mail.status, str(mail.data)) for mail in db.query(Mail)} == {("sent", "{}")}


def test_recovering_a_password_tells_nothing(browser, db, owner, emails):
    add_account(db, "disabled@example.com", 1, is_active=False)
    for email in ("nobody@example.com", "disabled@example.com", "not an email"):
        assert answer(browser.post("/auth/forgot-password", json={"email": email})) == (202, {})
    assert emails == []
    for _ in range(6):
        assert answer(browser.post("/auth/forgot-password", json={"email": "owner@example.com"})) == (202, {})
    assert len(emails) == 3


def test_a_link_to_recover_survives_logging_out_but_not_a_change(browser, db, owner, emails):
    token = create_reset_token(owner)
    client_of(owner).post("/auth/logout")
    assert browser.post("/auth/invitation", json={"token": token}).status_code == 400  # it is for something else
    db.refresh(owner)
    owner.is_active = False
    db.commit()
    assert answer(browser.post("/auth/reset-password", json={"token": token, "password": NEW_PASSWORD})) == BAD_LINK
    owner.is_active = True
    db.commit()
    assert browser.post("/auth/reset-password", json={"token": token, "password": NEW_PASSWORD}).status_code == 204


def test_recovering_takes_the_address_back_from_whoever_took_it(browser, db, emails):
    """Someone signed up with the address of another person, who then recovers it: the first password is useless."""
    browser.post("/auth/signup", json={"company_name": "Bar", "email": "victim@example.com", "password": PASSWORD})
    browser.post("/auth/forgot-password", json={"email": "victim@example.com"})
    assert browser.post("/auth/reset-password", json={"token": token_in(emails[-1]), "password": NEW_PASSWORD}).status_code == 204
    assert log_in(browser, "victim@example.com").status_code == 401
    assert log_in(browser, "victim@example.com", NEW_PASSWORD).json()["is_verified"] is True


def test_changing_the_email(browser, db, owner, emails):
    log_in(browser, "owner@example.com")
    def change(new_email="new@example.com", password=PASSWORD):
        return browser.post("/auth/change-email", json={"new_email": new_email, "password": password})

    assert answer(change(password="wrong password")) == (400, {"error": "The current password is not correct"})
    assert answer(change("owner@example.com")) == (400, {"error": "That is already the email of the account"})
    assert change().status_code == 202
    assert [email["data"]["to"] for email in emails] == ["new@example.com"]
    assert browser.get("/auth/me").json()["email"] == "owner@example.com"  # not until it is confirmed

    token = token_in(emails[0])
    def confirm(password=PASSWORD):
        return browser.post("/auth/confirm-email", json={"token": token, "password": password})
    # Reading the new mailbox is not enough: if the address was mistyped, it is of someone else
    assert answer(confirm("wrong password")) == (400, {"error": "The current password is not correct"})
    assert answer(confirm()) == (200, {"email": "new@example.com"})
    assert emails[-1]["data"]["to"] == "owner@example.com"  # so that a thief cannot do it in silence
    assert browser.get("/auth/me").status_code == 401
    assert log_in(browser, "new@example.com").status_code == 200
    assert answer(confirm()) == BAD_LINK


def test_changing_to_the_email_of_someone_else(browser, db, owner, emails):
    add_account(db, "taken@example.com", 1)
    log_in(browser, "owner@example.com")
    # It is not told when asking, only to whoever reads that mailbox
    assert browser.post("/auth/change-email", json={"new_email": "taken@example.com", "password": PASSWORD}).status_code == 202
    assert answer(browser.post("/auth/confirm-email", json={"token": token_in(emails[0]), "password": PASSWORD})) == (409, {"error": "Email already registered"})


def test_without_mail_there_is_no_change_of_email(browser, owner):
    log_in(browser, "owner@example.com")
    assert browser.post("/auth/change-email", json={"new_email": "new@example.com", "password": PASSWORD}).status_code == 409


def test_inviting_an_employee_without_email(branch, browser, db):  # noqa: F811
    invitation = branch.post("/employee/1/invite", json={}).json()
    assert (invitation["sent"], invitation["login"].startswith("employee.1.")) == (False, True)
    token = invitation["link"].split("token=")[1]
    [employee] = [row for row in branch.get("/branch/1/employees").json() if row["id"] == 1]
    assert (employee["access"], employee["login"]) == ("invited", invitation["login"])

    assert browser.post("/auth/invitation", json={"token": token}).json() == {
        "login": invitation["login"], "name": "Employee 1", "company": "Test Company", "language": "es",
    }
    me = browser.post("/auth/accept-invitation", json={"token": token, "password": NEW_PASSWORD, "language": "de"}).json()
    assert (me["role"], me["employee_id"], me["language"], me["is_verified"]) == ("employee", 1, "de", False)
    assert browser.get("/me/shifts", params={"from": "2027-01-04", "to": "2027-01-10"}).json() == []
    assert browser.get("/branch/1/employees").status_code == 403
    assert answer(browser.post("/auth/accept-invitation", json={"token": token, "password": PASSWORD})) == BAD_LINK
    assert log_in(browser, invitation["login"].upper(), NEW_PASSWORD).status_code == 200

    # Inviting again is how a forgotten password is recovered without email: it ends what there was
    again = branch.post("/employee/1/invite", json={}).json()
    assert again["login"] == invitation["login"] and db.query(Account).count() == 2
    assert browser.get("/auth/me").status_code == 401
    assert log_in(browser, again["login"], NEW_PASSWORD).status_code == 401
    assert branch.delete("/employee/1/access").status_code == 204
    assert answer(browser.post("/auth/invitation", json={"token": again["link"].split("token=")[1]})) == BAD_LINK


def test_inviting_an_employee_by_email(branch, browser, emails):  # noqa: F811
    invitation = branch.post("/employee/1/invite", json={"email": "Ana@example.com", "language": "de"}).json()
    # The link is not shown: only whoever reads that mailbox proves that it is theirs
    assert invitation == {"login": "ana@example.com", "sent": True, "link": None}
    [email] = emails
    assert (email["data"]["to"], email["data"]["subject"]) == ("ana@example.com", "Dein Zugang zu deinen Schichten")
    me = browser.post("/auth/accept-invitation", json={"token": token_in(email), "password": NEW_PASSWORD, "language": "de"}).json()
    assert me["is_verified"] is True
    assert answer(branch.post("/employee/2/invite", json={"email": "ana@example.com"})) == (409, {"error": "Email already registered"})
    assert answer(branch.post("/employee/2/invite", json={"email": "owner@example.com"})) == (409, {"error": "Email already registered"})


def test_inviting_again_with_another_email(branch, browser, emails, db):  # noqa: F811
    """It takes the account to another mailbox, so the one it had hears about it and it is written down."""
    branch.post("/employee/1/invite", json={"email": "ana@example.com"})
    me = browser.post("/auth/accept-invitation", json={"token": token_in(emails[0]), "password": NEW_PASSWORD})
    assert me.status_code == 200
    branch.post("/employee/1/invite", json={"email": "other@example.com"})
    assert {email["data"]["to"] for email in emails[1:]} == {"ana@example.com", "other@example.com"}
    assert browser.get("/me/shifts", params={"from": "2027-01-04", "to": "2027-01-10"}).status_code == 401
    assert db.query(AuditEntry).filter(AuditEntry.action == "employee.login_changed").count() == 1


def test_an_invitation_handed_over_does_not_verify_the_email(branch, browser, db):  # noqa: F811
    link = branch.post("/employee/1/invite", json={"email": "ana@example.com"}).json()["link"]
    me = browser.post("/auth/accept-invitation", json={"token": link.split("token=")[1], "password": NEW_PASSWORD}).json()
    assert (me["email"], me["is_verified"]) == ("ana@example.com", False)
    assert db.query(AuditEntry).filter(AuditEntry.action == "employee.invited").one().data == {"by": "link"}


def test_removing_the_access_is_told(branch, browser, emails, db):  # noqa: F811
    """Otherwise a manager could take the account of an employee without them knowing, by removing it and inviting another address."""
    branch.post("/employee/1/invite", json={"email": "ana@example.com", "language": "de"})
    branch.delete("/employee/1/access")
    assert [email["data"]["to"] for email in emails] == ["ana@example.com"]  # only the invitation: nobody had accepted it
    branch.post("/employee/1/invite", json={"email": "ana@example.com", "language": "de"})
    browser.post("/auth/accept-invitation", json={"token": token_in(emails[-1]), "password": NEW_PASSWORD, "language": "de"})
    assert branch.delete("/employee/1/access").status_code == 204
    assert (emails[-1]["data"]["to"], emails[-1]["data"]["subject"]) == ("ana@example.com", "Du hast keinen Zugriff mehr auf deine Schichten")


def test_when_an_employee_leaves(branch, browser, db):  # noqa: F811
    token = branch.post("/employee/1/invite", json={}).json()["link"].split("token=")[1]
    browser.post("/auth/accept-invitation", json={"token": token, "password": NEW_PASSWORD})
    shift = {"start_date_time": "2090-01-02T10:00", "end_date_time": "2090-01-02T16:00", "date": "2090-01-02", "role_id": 1, "employee_id": 1}
    branch.post("/shift/", json=shift)

    leave = {"is_active": False}
    assert answer(branch.patch("/employee/1", json=leave)) == (409, {"error": "The employee still has upcoming shifts"})
    branch.delete("/shift/1")
    assert branch.patch("/employee/1", json=leave).json()["is_active"] is False
    assert browser.get("/auth/me").status_code == 401
    assert answer(branch.post("/shift/", json=shift)) == (409, {"error": "The employee is not active"})
    assert answer(branch.post("/employee/1/invite", json={})) == (409, {"error": "The employee is not active"})
    assert branch.patch("/employee/1", json={"is_active": True}).status_code == 200
    assert log_in(browser, db.query(Account).filter(Account.employee_id == 1).one().email, NEW_PASSWORD).status_code == 403


def test_erasing_an_employee_leaves_nothing_of_them(branch, browser, db):  # noqa: F811
    from tests.test_permissions import everything
    branch.patch("/employee/1", json={"name": "Unmistakable Name"})
    token = branch.post("/employee/1/invite", json={"email": "unmistakable@example.com"}).json()["link"].split("token=")[1]
    browser.post("/auth/accept-invitation", json={"token": token, "password": NEW_PASSWORD})
    browser.post("/me/requests", json={"kind": "vacation", "first_date": "2090-03-01", "last_date": "2090-03-02", "note": "Unmistakable note"})
    branch.post("/shift/", json={"start_date_time": "2025-01-06T10:00", "end_date_time": "2025-01-06T16:00", "date": "2025-01-06", "role_id": 1, "employee_id": 1})
    week = branch.get("/branch/1/schedule/2025-01-06").json()
    assert branch.post("/branch/1/schedule/2025-01-06/publish", json={"revision": week["revision"]}).status_code == 201
    assert "nmistakable" in repr(everything(db))

    assert branch.delete("/employee/1").status_code == 200
    assert "nmistakable" not in repr(everything(db))
    # The history of the week is still there, without saying who it was
    assert [shift["employee_id"] for shift in branch.get("/version/1").json()["shifts"]] == [None]


def test_when_the_subscription_ends(branch, browser, db, monkeypatch):  # noqa: F811
    company = db.get(Company, 1)
    company.subscription, company.paid_until = "active", date.today() + timedelta(days=2)
    db.commit()
    assert branch.patch("/employee/1", json={"name": "New"}).status_code == 200

    company.paid_until = date.today() - timedelta(days=2)
    db.commit()
    ended = (403, {"error": "The subscription has ended: nothing can be changed until it is renewed"})
    assert answer(branch.patch("/employee/1", json={"name": "Newer"})) == ended
    assert answer(branch.post("/branch/1/schedule/generate", json={})) == ended
    # Nothing is held hostage: reading, taking the data away, erasing people, and the account itself
    for url in ("/branch/1/employees", "/company/1/export", "/employee/1/export", "/audit/"):
        assert branch.get(url).status_code == 200
    db.add(Account(email="ana@example.com", hashed_password="x", role="employee", company_id=1, employee_id=1))
    db.commit()
    assert branch.delete("/employee/1/access").status_code in (200, 204)
    assert branch.delete("/employee/2").status_code == 200
    assert branch.post("/auth/change-password", json={"current_password": PASSWORD, "new_password": NEW_PASSWORD}).status_code == 200


def test_a_suspended_company(branch, browser, db):  # noqa: F811
    db.get(Company, 1).is_suspended = True
    db.commit()
    for response in (branch.get("/auth/me"), branch.get("/branch/1"), log_in(browser, "owner@example.com")):
        assert answer(response) == (403, {"error": "This company is suspended. Contact support"})
    owner = db.query(Account).one()
    for path, token in (("reset-password", create_reset_token(owner)), ("accept-invitation", create_invitation_token(owner))):
        assert browser.post(f"/auth/{path}", json={"token": token, "password": NEW_PASSWORD}).status_code == 403


def test_a_trial(browser, db, monkeypatch):
    monkeypatch.setattr(settings, "trial_days", 30)
    body = {"company_name": "Bar", "email": "a@example.com", "password": PASSWORD, "time_zone": "America/Montevideo", "currency": "UYU"}
    rules = browser.post("/auth/signup", json=body).json()["account"]["settings"]
    assert (rules["subscription"], rules["time_zone"], rules["currency"]) == ("trial", "America/Montevideo", "UYU")
    assert 29 <= (date.fromisoformat(rules["paid_until"]) - date.today()).days <= 31
    assert browser.post("/auth/signup", json={**body, "email": "b@example.com", "time_zone": "Mars/Base"}).status_code == 422
