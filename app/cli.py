"""
Accounts from the server's console, for whoever has access to it:

    python -m app.cli create-owner --company-name "La Esquina"     a new company and its owner
    python -m app.cli create-owner --company-id 1     the owner of a company that has none
    python -m app.cli reset-password                  a new password for an owner who forgot it

The email and the password are asked for, so that they are not left in the history of the console.
With --password-stdin they are read from the standard input, one on each line.
"""
import argparse
import sys
from getpass import getpass

from pydantic import TypeAdapter, ValidationError

from app.crud.account import EMAIL_IN_USE, get_account_by_email, set_password
from app.auth.security import hash_password
from app.db.db import SessionLocal
from app.db.errors import commit_unique
from app.exceptions.customError import CustomError
from app.models import Account, Company
from app.models.account import OWNER
from app.schemas.common import Email, Name, NewPassword


def _ask(from_stdin: bool):
    if from_stdin:
        sys.stdin.reconfigure(encoding="utf-8")
        email, password = (sys.stdin.readline().rstrip("\r\n") for _ in range(2))
    else:
        email, password = input("Email: "), getpass("Password: ")
        if getpass("Repeat the password: ") != password:
            raise CustomError(400, "The passwords are not the same")
    try:
        return TypeAdapter(Email).validate_python(email.strip()), TypeAdapter(NewPassword).validate_python(password)
    except ValidationError as e:
        raise CustomError(400, "; ".join(item["msg"] for item in e.errors(include_input=False))) from None


def create_owner(db, company_id: int | None, company_name: str | None, from_stdin: bool):
    if company_name is not None:
        try:
            company = Company(name=TypeAdapter(Name).validate_python(company_name))
        except ValidationError as e:
            raise CustomError(400, "; ".join(item["msg"] for item in e.errors(include_input=False))) from None
    email, password = _ask(from_stdin)
    if company_name is None:
        # Locked, so that two of these at once cannot both find it without an owner.
        company = db.query(Company).filter(Company.id == company_id).with_for_update().first()
        if not company:
            raise CustomError(404, "Company not found")
    if company_name is None and db.query(Account).filter(Account.company_id == company_id, Account.role == OWNER).first():
        raise CustomError(409, "The company already has an owner")
    if get_account_by_email(db, email):
        raise CustomError(409, EMAIL_IN_USE)
    # Whoever can run this is trusted about the address.
    db.add(Account(email=email, hashed_password=hash_password(password), role=OWNER, company=company, is_verified=True))
    commit_unique(db, EMAIL_IN_USE)
    return "Owner created"


def reset_password(db, from_stdin: bool):
    email, password = _ask(from_stdin)
    account = get_account_by_email(db, email)
    if not account or account.role != OWNER:
        raise CustomError(404, "There is no owner with that email")
    set_password(account, password)
    db.commit()
    return "Password changed. All the sessions of the account were closed"


def main(args=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create-owner")
    company = create.add_mutually_exclusive_group(required=True)
    company.add_argument("--company-id", type=int)
    company.add_argument("--company-name")
    for command in (create, commands.add_parser("reset-password")):
        command.add_argument("--password-stdin", action="store_true", help="read the email and the password from the standard input")
    options = parser.parse_args(args)

    with SessionLocal() as db:
        try:
            if options.command == "create-owner":
                print(create_owner(db, options.company_id, options.company_name, options.password_stdin))
            else:
                print(reset_password(db, options.password_stdin))
        except CustomError as e:
            print(e.detail, file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
