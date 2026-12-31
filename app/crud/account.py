import hmac
from datetime import timedelta
from secrets import randbelow
from unicodedata import normalize

from fastapi import status
from sqlalchemy.orm import Session, object_session

from app.auth.jwt_auth import CHANGE_EMAIL, INVITATION, RESET_PASSWORD, VERIFY_EMAIL, password_mark, read_token
from app.auth.scope import get_visible, lock_row
from app.auth.security import hash_password, temporary_password, verify_password
from app.auth.sessions import not_authenticated, suspended
from app.config import settings
from app.crud.audit import record
from app.db.errors import commit_unique
from app.exceptions.customError import CustomError
from app.mail.outbox import queue_mail
from app.models import Account, Branch, Company, Employee
from app.models.account import EMPLOYEE, MANAGER, OWNER
from app.push import unsubscribe
from app.schemas.account import ManagerCreate, ManagerUpdate, Signup
from app.utils.clock import today, utcnow

EMAIL_IN_USE = "Email already registered"
BAD_LINK = "Invalid or expired token"


def get_account_by_email(db: Session, email: str):
    if "\x00" in email:  # PostgreSQL does not accept it, and it cannot be in an address
        return None
    return db.query(Account).filter(Account.email == email).first()

def _check_email_is_free(db: Session, email: str):
    if get_account_by_email(db, email):
        raise CustomError(status.HTTP_409_CONFLICT, EMAIL_IN_USE)

def set_password(account: Account, password: str, must_change: bool = False):
    """It also ends all the sessions of the account."""
    account.hashed_password = hash_password(password)
    account.must_change_password = must_change
    end_sessions(account)

def end_sessions(account: Account):
    account.token_version = Account.token_version + 1  # added by the database, so that none is lost
    if db := object_session(account):
        unsubscribe(db, account)  # nor do they get notices any more where they had logged in


def authenticate(db: Session, email: str, password: str):
    account = get_account_by_email(db, email)
    if not verify_password(password, account.hashed_password if account else None):
        raise CustomError(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")
    if not account.is_active:
        raise CustomError(status.HTTP_403_FORBIDDEN, "This account is disabled")
    if account.company.is_suspended:
        raise suspended()
    # Employees may not have an email. If they have one that is not verified, it only gets no notifications.
    if settings.mail_enabled and not account.is_verified and account.role != EMPLOYEE:
        raise CustomError(status.HTTP_403_FORBIDDEN, "Email not verified")
    return account

def create_company_with_owner(db: Session, data: Signup):
    _check_email_is_free(db, data.email)
    company = Company(name=data.company_name, time_zone=data.time_zone, currency=data.currency)
    if settings.trial_days:
        company.subscription, company.paid_until = "trial", today(company) + timedelta(days=settings.trial_days)
    owner = Account(email=data.email, hashed_password=hash_password(data.password), role=OWNER, company=company, language=data.language)
    db.add(owner)
    if settings.mail_enabled:
        queue_mail(db, owner, "verify_email")
    commit_unique(db, EMAIL_IN_USE)
    record(db, owner, "company.created", company.id)
    db.commit()
    return owner

def verify_email(db: Session, token: str, password: str):
    """
    The password is also needed. Otherwise someone could sign up with the address of another person, wait
    for them to open the link, and have an account that seems to be theirs.
    """
    claims = read_token(token, VERIFY_EMAIL)
    account = db.get(Account, int(claims["sub"])) if claims else None
    if not account or account.email != claims.get("email"):
        raise CustomError(status.HTTP_400_BAD_REQUEST, BAD_LINK)
    if not verify_password(password, account.hashed_password):
        raise CustomError(status.HTTP_400_BAD_REQUEST, "The current password is not correct")
    account.is_verified = True
    db.commit()
    return account

def _open_link(db: Session, token: str, purpose: str):
    """The account of a link that works once, locked, and what the link says. Two uses at once: only one finds it."""
    claims = read_token(token, purpose)
    account = db.get(Account, int(claims["sub"])) if claims else None
    if account:
        account = lock_row(db, account)
    if not account or not account.is_active or not hmac.compare_digest(password_mark(account), str(claims.get("mark"))):
        raise CustomError(status.HTTP_400_BAD_REQUEST, BAD_LINK)
    if account.company.is_suspended:
        raise suspended()
    return account, claims

def ask_for_password_reset(db: Session, email: str):
    """It runs after answering, so that neither the answer nor its time tell whether the account exists."""
    account = get_account_by_email(db, email)
    if account and account.is_active:
        queue_mail(db, account, "reset_password")
        db.commit()

def reset_password(db: Session, token: str, password: str):
    account, _ = _open_link(db, token, RESET_PASSWORD)
    set_password(account, password)
    account.is_verified = True  # the link arrived at that address
    record(db, account, "password.reset", account.id)
    queue_mail(db, account, "password_changed")
    db.commit()
    return account

def read_invitation(db: Session, token: str):
    account, _ = _open_link(db, token, INVITATION)
    db.rollback()  # only looking
    return account

def accept_invitation(db: Session, token: str, password: str, language: str):
    account, claims = _open_link(db, token, INVITATION)
    set_password(account, password)
    account.language = language
    # A link that was handed over in person proves nothing about the address.
    account.is_verified = account.has_email and claims.get("by") == "mail"
    record(db, account, "invitation.accepted", account.employee_id)
    db.commit()
    return account

def ask_for_email_change(db: Session, account: Account, new_email: str, password: str):
    if not settings.mail_enabled:
        raise CustomError(status.HTTP_409_CONFLICT, "There is no mail provider to verify the new address")
    if not verify_password(password, account.hashed_password):
        raise CustomError(status.HTTP_400_BAD_REQUEST, "The current password is not correct")
    if new_email == account.email:
        raise CustomError(status.HTTP_400_BAD_REQUEST, "That is already the email of the account")
    # If it belongs to another account it is not told here: whoever owns the address will see it when confirming.
    queue_mail(db, account, "change_email", to_email=new_email, new_email=new_email)
    db.commit()

def confirm_email_change(db: Session, token: str, password: str):
    """With the password for the same reason as in `verify_email`: opening the link is not enough."""
    account, claims = _open_link(db, token, CHANGE_EMAIL)
    if not verify_password(password, account.hashed_password):
        raise CustomError(status.HTTP_400_BAD_REQUEST, "The current password is not correct")
    _check_email_is_free(db, claims["email"])
    old_email, had_email = account.email, account.has_email
    if had_email:
        queue_mail(db, account, "email_changed", to_email=old_email)
    account.email, account.is_verified = claims["email"], True
    end_sessions(account)
    record(db, account, "email.changed", account.id)
    commit_unique(db, EMAIL_IN_USE)
    return account

def change_password(db: Session, account: Account, current_password: str, new_password: str):
    # If the password is reset or the account disabled at the same time, that wins.
    version = account.token_version
    account = lock_row(db, account)
    if account.token_version != version:
        raise not_authenticated()

    if not verify_password(current_password, account.hashed_password):
        raise CustomError(status.HTTP_400_BAD_REQUEST, "The current password is not correct")
    if new_password == current_password:
        raise CustomError(status.HTTP_400_BAD_REQUEST, "The new password must be different")
    set_password(account, new_password)
    record(db, account, "password.changed", account.id)
    queue_mail(db, account, "password_changed")
    db.commit()
    return account


def user_name_for(db: Session, name: str) -> str:
    """For employees without an email, such as ana.perez.4821. It says nothing about where they work."""
    plain = normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    words = "".join(char if char.isalnum() else " " for char in plain).split()[:2]
    while True:
        user_name = ".".join([*(word[:20] for word in words), f"{randbelow(9000) + 1000}"]) if words else f"persona.{randbelow(900_000) + 100_000}"
        if not get_account_by_email(db, user_name):
            return user_name

def invite_employee(db: Session, account: Account, employee_id: int, email: str | None, language: str):
    """
    Gives an employee access to their shifts, or a new link if they lost it or forgot their password: the
    previous password and links stop working. Returns the account; the caller decides how the link arrives.
    """
    employee = lock_row(db, get_visible(db, account, Employee, employee_id))
    if not employee.is_active:
        raise CustomError(status.HTTP_409_CONFLICT, "The employee is not active")
    invited = db.query(Account).filter(Account.employee_id == employee_id).first()
    if email and (not invited or invited.email != email):
        _check_email_is_free(db, email)
    if not invited:
        invited = Account(role=EMPLOYEE, employee_id=employee_id, company_id=account.company_id, email=email or user_name_for(db, employee.name), token_version=0)
        db.add(invited)
    elif email and email != invited.email:
        if invited.has_email:
            queue_mail(db, invited, "email_changed", to_email=invited.email)
        record(db, account, "employee.login_changed", employee_id)
        invited.email, invited.is_verified = email, False
    invited.language = language
    invited.is_active = True
    invited.hashed_password = hash_password(temporary_password())  # nobody knows it
    invited.must_change_password = True
    invited.created_at, invited.mail_failed = utcnow(), False  # an invitation that nobody accepts is deleted: see app/worker.py
    if invited.id:
        end_sessions(invited)
    by_mail = settings.mail_enabled and invited.has_email
    if by_mail:
        queue_mail(db, invited, "invitation")
    record(db, account, "employee.invited", employee_id, by="mail" if by_mail else "link")
    commit_unique(db, EMAIL_IN_USE)
    return invited, by_mail

def remove_employee_access(db: Session, account: Account, employee_id: int):
    get_visible(db, account, Employee, employee_id)
    removed = db.query(Account).filter(Account.employee_id == employee_id).first()
    if removed:
        if removed.has_email and removed.is_verified:
            # In the name of whoever removes it, because the emails of an account are deleted with it.
            queue_mail(db, account, "access_removed", to_email=removed.email, language=removed.language)
        db.query(Account).filter(Account.id == removed.id).delete(synchronize_session=False)
    record(db, account, "employee.access_removed", employee_id)
    db.commit()


def finish_tour(db: Session, account: Account):
    account.tour_pending = False
    db.commit()

def _managers(db: Session, owner: Account):
    return db.query(Account).filter(Account.company_id == owner.company_id, Account.role == MANAGER)

def _get_manager(db: Session, owner: Account, manager_id: int):
    manager = _managers(db, owner).filter(Account.id == manager_id).with_for_update(key_share=True).first()
    if not manager:
        raise CustomError(status.HTTP_404_NOT_FOUND, "Manager not found")
    return manager

def get_managers(db: Session, owner: Account, skip: int, limit: int):
    return _managers(db, owner).order_by(Account.id).offset(skip).limit(limit).all()

def create_manager(db: Session, owner: Account, data: ManagerCreate):
    get_visible(db, owner, Branch, data.branch_id)
    _check_email_is_free(db, data.email)
    password = temporary_password()
    manager = Account(
        email=data.email, hashed_password=hash_password(password), role=MANAGER,
        company_id=owner.company_id, branch_id=data.branch_id, must_change_password=True, tour_pending=True, language=owner.language,
    )
    db.add(manager)
    queue_mail(db, manager, "verify_email")
    commit_unique(db, EMAIL_IN_USE)
    record(db, owner, "manager.created", manager.id, branch_id=manager.branch_id)
    db.commit()
    return manager, password

def update_manager(db: Session, owner: Account, manager_id: int, data: ManagerUpdate):
    manager = _get_manager(db, owner, manager_id)
    if data.branch_id is not None:
        get_visible(db, owner, Branch, data.branch_id)
        manager.branch_id = data.branch_id
    if data.is_active is not None:
        if manager.is_active and not data.is_active:
            end_sessions(manager)
        manager.is_active = data.is_active
    record(db, owner, "manager.updated", manager_id, branch_id=manager.branch_id, is_active=manager.is_active)
    db.commit()
    return manager

def reset_manager_password(db: Session, owner: Account, manager_id: int):
    manager = _get_manager(db, owner, manager_id)
    password = temporary_password()
    set_password(manager, password, must_change=True)
    record(db, owner, "manager.password_reset", manager_id)
    db.commit()
    return manager, password

def delete_manager(db: Session, owner: Account, manager_id: int):
    db.delete(_get_manager(db, owner, manager_id))
    record(db, owner, "manager.deleted", manager_id)
    db.commit()
