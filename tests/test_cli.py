import os
import subprocess
import sys

import pytest

from app import cli
from app.models import AuditEntry, Company
from tests.conftest import PASSWORD, add_account

NEW_PASSWORD = "una contraseña nueva"


def run(*args, stdin=""):
    """In another process, as it is really used."""
    result = subprocess.run(
        [sys.executable, "-m", "app.cli", *args], input=stdin.encode(), capture_output=True, cwd=os.path.dirname(os.path.dirname(__file__)),
    )
    return result.returncode, (result.stdout + result.stderr).decode(errors="replace").strip()


def test_create_owner(db, browser):
    db.add(Company(name="Old company"))
    db.commit()
    create = ("create-owner", "--company-id", "1", "--password-stdin")

    assert run(*create, stdin="ana@example.com\nshort\n")[0] == 1
    assert run("create-owner", "--company-id", "9", "--password-stdin", stdin=f"ana@example.com\n{PASSWORD}\n") == (1, "Company not found")
    assert run(*create, stdin=f"Ana@Example.com\n{NEW_PASSWORD}\n") == (0, "Owner created")
    assert run(*create, stdin=f"eva@example.com\n{PASSWORD}\n") == (1, "The company already has an owner")

    me = browser.post("/auth/login", json={"email": "ana@example.com", "password": NEW_PASSWORD}).json()
    assert (me["role"], me["company"]["name"], me["is_verified"]) == ("owner", "Old company", True)


def test_create_company_with_its_owner(db, browser):
    create = ("create-owner", "--company-name")
    answers = f"ana@example.com\n{PASSWORD}\n"

    assert run(*create, " ", "--password-stdin", stdin=answers)[0] == 1
    assert db.query(Company).count() == 0
    assert run(*create, " New company ", "--password-stdin", stdin=answers) == (0, "Owner created")
    assert run(*create, "Another one", "--password-stdin", stdin=answers) == (1, "Email already registered")
    assert [company.name for company in db.query(Company)] == ["New company"]

    me = browser.post("/auth/login", json={"email": "ana@example.com", "password": PASSWORD}).json()
    assert (me["role"], me["company"]["name"]) == ("owner", "New company")


def test_reset_password(client, db, monkeypatch, capsys):
    client.post("/branch/", json={"address": "Street 1", "company_id": 1})
    add_account(db, "manager@example.com", 1, branch_id=1)
    answers = {"Password: ": NEW_PASSWORD, "Repeat the password: ": NEW_PASSWORD}
    monkeypatch.setattr(cli, "getpass", answers.get)

    monkeypatch.setattr("builtins.input", lambda _: "manager@example.com")
    assert cli.main(["reset-password"]) == 1
    monkeypatch.setattr("builtins.input", lambda _: "Owner@example.com")
    assert client.get("/auth/me").status_code == 200
    assert cli.main(["reset-password"]) == 0
    assert client.get("/auth/me").status_code == 401

    answers["Repeat the password: "] = "another one"
    assert cli.main(["reset-password"]) == 1
    output = capsys.readouterr()
    assert "There is no owner with that email" in output.err and "The passwords are not the same" in output.err
    assert NEW_PASSWORD not in output.out + output.err


def test_a_password_is_never_an_argument():
    with pytest.raises(SystemExit):
        cli.main(["reset-password", "--password", "x"])


def test_managing_a_company(client, other_company, db, monkeypatch, capsys):
    def call(*args):
        code = cli.main(list(args))
        output = capsys.readouterr()
        return code, (output.out + output.err).strip()

    client.post("/branch/", json={"address": "Street 1", "company_id": 1})
    client.post("/employee/", json={"name": "Ana", "monthly_hours": 100, "branch_id": 1})
    listed = call("companies")[1].splitlines()
    assert len(listed) == 3 and listed[1].split()[:3] == ["1", "1", "1"] and listed[1].endswith("Test Company")
    assert call("subscription", "--company-id", "1", "--status", "active", "--paid-until", "2020-01-31") == (0, "Test Company: active, paid until 2020-01-31")
    assert client.post("/branch/", json={"address": "Street 2", "company_id": 1}).status_code == 403
    assert other_company.post("/branch/", json={"address": "Street 2", "company_id": 2}).status_code == 201
    assert call("subscription", "--company-id", "1", "--status", "none")[0] == 0
    assert client.post("/branch/", json={"address": "Street 2", "company_id": 1}).status_code == 201

    call("suspend", "--company-id", "1")
    assert client.get("/branch/").status_code == 403
    call("reactivate", "--company-id", "1")
    assert client.get("/branch/").status_code == 200
    assert '"name": "Ana"' in call("export", "--company-id", "1")[1]
    assert "company.suspended" in call("activity", "--company-id", "1")[1]
    assert call("diagnostics")[0] == 0
    assert call("suspend", "--company-id", "9") == (1, "Company not found")
    assert {"company.suspended", "support.exported", "support.activity_read"} <= {entry.action for entry in db.query(AuditEntry)}

    monkeypatch.setattr("builtins.input", lambda _: "Another name")
    assert call("delete-company", "--company-id", "1")[0] == 1
    assert client.get("/branch/").status_code == 200
    monkeypatch.setattr("builtins.input", lambda _: "Test Company")
    assert call("delete-company", "--company-id", "1")[0] == 0
    assert client.get("/branch/").status_code == 401
    assert [company.name for company in db.query(Company)] == ["Other Company"]
