import os
import subprocess
import sys

import pytest

from app import cli
from app.models import Company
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
