"""
Administration from the server's console, for whoever has access to it:

    python -m app.cli create-owner --company-name "La Esquina"     a new company and its owner
    python -m app.cli create-owner --company-id 1     the owner of a company that has none
    python -m app.cli reset-password                  a new password for an owner who forgot it

    python -m app.cli companies                       every company, its size and its subscription
    python -m app.cli diagnostics                     emails that wait or failed, what the assistant spent, and the version of the database
    python -m app.cli activity --company-id 1         the last things that were done in a company
    python -m app.cli subscription --company-id 1 --status active --paid-until 2027-01-31
    python -m app.cli suspend --company-id 1          nobody of the company can log in (reactivate undoes it)
    python -m app.cli export --company-id 1 > file    everything the company has, as JSON
    python -m app.cli push-key                        a key for VAPID_PRIVATE_KEY, to send notices to the telephones
    python -m app.cli delete-company --company-id 1   for ever: it asks for the name

The email and the password are asked for, so that they are not left in the history of the console.
With --password-stdin they are read from the standard input, one on each line.
"""
import argparse
import json
import sys
from datetime import date, timedelta
from getpass import getpass

from fastapi.encoders import jsonable_encoder
from pydantic import TypeAdapter, ValidationError
from sqlalchemy import func, text

from app.auth.security import hash_password
from app.config import settings
from app.crud.account import EMAIL_IN_USE, get_account_by_email, set_password
from app.crud.audit import record_as_support
from app.crud.export import export_company
from app.db.db import SessionLocal
from app.db.errors import commit_unique
from app.exceptions.customError import CustomError
from app.models import Account, AssistantUsage, AuditEntry, Branch, Company, Employee, Mail, Push, PushSubscription, TimeEntry
from app.models.account import OWNER
from app.models.company import SUBSCRIPTIONS
from app.push import new_private_key
from app.schemas.common import Email, Name, NewPassword
from app.utils.clock import today, utcnow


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

def _company(db, company_id: int) -> Company:
    """Locked until the end of the command."""
    company = db.query(Company).filter(Company.id == company_id).with_for_update().first()
    if not company:
        raise CustomError(404, "Company not found")
    return company


def create_owner(db, options):
    if options.company_name is not None:
        try:
            company = Company(name=TypeAdapter(Name).validate_python(options.company_name))
        except ValidationError as e:
            raise CustomError(400, "; ".join(item["msg"] for item in e.errors(include_input=False))) from None
    email, password = _ask(options.password_stdin)
    if options.company_name is None:
        # Locked, so that two of these at once cannot both find it without an owner.
        company = _company(db, options.company_id)
        if db.query(Account).filter(Account.company_id == company.id, Account.role == OWNER).first():
            raise CustomError(409, "The company already has an owner")
    if get_account_by_email(db, email):
        raise CustomError(409, EMAIL_IN_USE)
    # Whoever can run this is trusted about the address.
    db.add(Account(email=email, hashed_password=hash_password(password), role=OWNER, company=company, is_verified=True))
    commit_unique(db, EMAIL_IN_USE)
    record_as_support(db, company.id, "owner.created")
    db.commit()
    return "Owner created"

def reset_password(db, options):
    email, password = _ask(options.password_stdin)
    account = get_account_by_email(db, email)
    if not account or account.role != OWNER:
        raise CustomError(404, "There is no owner with that email")
    set_password(account, password)
    record_as_support(db, account.company_id, "password.reset")
    db.commit()
    return "Password changed. All the sessions of the account were closed"

def companies(db, options):
    def count(model, *conditions):
        return dict(db.query(Branch.company_id, func.count(model.id)).join(Branch, model.branch_id == Branch.id).filter(*conditions).group_by(Branch.company_id).all())
    branches = dict(db.query(Branch.company_id, func.count(Branch.id)).group_by(Branch.company_id).all())
    employees = count(Employee, Employee.is_active)
    last = dict(db.query(AuditEntry.company_id, func.max(AuditEntry.created_at)).group_by(AuditEntry.company_id).all())
    lines = [f"{'id':>5}  {'branches':>8}  {'people':>6}  {'last use':<10}  {'subscription':<12}  {'paid until':<10}  name"]
    for company in db.query(Company).order_by(Company.id):
        used = last.get(company.id)
        state = "suspended" if company.is_suspended else company.subscription
        lines.append(
            f"{company.id:>5}  {branches.get(company.id, 0):>8}  {employees.get(company.id, 0):>6}  {used.date().isoformat() if used else '-':<10}"
            f"  {state:<12}  {company.paid_until.isoformat() if company.paid_until else '-':<10}  {company.name}"
        )
    return "\n".join(lines)

def diagnostics(db, options):
    lines = [f"emails {status}: {count}" for status, count in db.query(Mail.status, func.count(Mail.id)).group_by(Mail.status).order_by(Mail.status)]
    for kind, count in db.query(Mail.kind, func.count(Mail.id)).filter(Mail.status == "failed").group_by(Mail.kind):
        lines.append(f"  failed {kind}: {count}")
    lines.append(f"notices for telephones that wait: {db.query(func.count(Push.id)).scalar()}, telephones: {db.query(func.count(PushSubscription.id)).scalar()}")
    if settings.anthropic_api_key:
        answers, cost = db.query(func.count(AssistantUsage.id), func.coalesce(func.sum(AssistantUsage.cost), 0)).filter(AssistantUsage.created_at > utcnow() - timedelta(days=30)).one()
        lines.append(f"assistant, last 30 days: {answers} answers, US$ {cost / 1_000_000:.2f} of {settings.assistant_total_limit / 1_000_000:.2f}")
    if db.get_bind().dialect.name == "postgresql":
        lines.append(f"database version: {db.execute(text('SELECT version_num FROM alembic_version')).scalar()}")  # noqa: S608
        lines.append(f"database size: {db.execute(text('SELECT pg_size_pretty(pg_database_size(current_database()))')).scalar()}")
    return "\n".join(lines) or "nothing to tell"

def activity(db, options):
    company = _company(db, options.company_id)
    entries = db.query(AuditEntry).filter(AuditEntry.company_id == company.id).order_by(AuditEntry.id.desc()).limit(options.limit).all()
    record_as_support(db, company.id, "support.activity_read")
    db.commit()
    return "\n".join(f"{e.created_at:%Y-%m-%d %H:%M} UTC  {e.actor:<8} {e.account_id or '-'!s:>5}  {e.action} {e.entity_id or ''} {json.dumps(e.data)}" for e in entries)

def subscription(db, options):
    company = _company(db, options.company_id)
    company.subscription, company.paid_until = options.status, options.paid_until
    paid = options.paid_until.isoformat() if options.paid_until else None
    record_as_support(db, company.id, "subscription.updated", status=options.status, paid_until=paid)
    db.commit()
    return f"{company.name}: {options.status}, paid until {paid or 'no limit'}"

def suspend(db, options, value=True):
    company = _company(db, options.company_id)
    company.is_suspended = value
    record_as_support(db, company.id, "company.suspended" if value else "company.reactivated")
    db.commit()
    return f"{company.name} is {'suspended' if value else 'active again'}"

def export(db, options):
    company = _company(db, options.company_id)
    data = export_company(db, Account(company_id=company.id))
    record_as_support(db, company.id, "support.exported")
    db.commit()
    return json.dumps(jsonable_encoder(data), ensure_ascii=False, indent=1)

def delete_company(db, options):
    company = _company(db, options.company_id)
    people = db.query(Employee.id).join(Branch).filter(Branch.company_id == company.id).count()
    hours = db.query(TimeEntry.id).join(TimeEntry.branch).filter(Branch.company_id == company.id, TimeEntry.date > today(company) - timedelta(days=731)).count()
    print(f"This deletes '{company.name}' for ever: its accounts, {people} people and all their shifts.", file=sys.stderr)
    if hours:
        print(f"It has {hours} days of worked time of the last two years, which the company may still have to keep (in Germany, MiLoG 17). Give it its copy first.", file=sys.stderr)
    if (sys.stdin.readline() if options.name_stdin else input("Write its name to go on: ")).strip() != company.name:
        raise CustomError(400, "That is not its name. Nothing was deleted")
    db.delete(company)
    db.commit()
    return "Deleted. It is still in the backups until they expire (docs/DISASTER_RECOVERY.md)"


def push_key(db, options):
    """With another one, everybody has to accept the notices again."""
    return new_private_key()


COMMANDS = {
    "create-owner": create_owner, "reset-password": reset_password, "companies": companies, "diagnostics": diagnostics, "activity": activity,
    "subscription": subscription, "suspend": suspend, "reactivate": lambda db, options: suspend(db, options, False), "export": export, "push-key": push_key, "delete-company": delete_company,
}

def main(args=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    parsers = {name: commands.add_parser(name) for name in COMMANDS}

    company = parsers["create-owner"].add_mutually_exclusive_group(required=True)
    company.add_argument("--company-id", type=int)
    company.add_argument("--company-name")
    for name in ("create-owner", "reset-password"):
        parsers[name].add_argument("--password-stdin", action="store_true", help="read the email and the password from the standard input")
    for name in ("activity", "subscription", "suspend", "reactivate", "export", "delete-company"):
        parsers[name].add_argument("--company-id", type=int, required=True)
    parsers["activity"].add_argument("--limit", type=int, default=50)
    parsers["subscription"].add_argument("--status", choices=SUBSCRIPTIONS, required=True)
    parsers["subscription"].add_argument("--paid-until", type=date.fromisoformat, help="after this day nothing can be changed; without it there is no limit")
    parsers["delete-company"].add_argument("--name-stdin", action="store_true", help="read the name from the standard input")
    options = parser.parse_args(args)

    with SessionLocal() as db:
        try:
            print(COMMANDS[options.command](db, options))
        except CustomError as e:
            print(e.detail, file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
