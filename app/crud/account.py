from fastapi import status
from sqlalchemy.orm import Session

from app.auth.jwt_auth import VERIFY_EMAIL, read_token
from app.auth.scope import get_visible, lock_row
from app.auth.security import hash_password, temporary_password, verify_password
from app.auth.sessions import not_authenticated
from app.config import settings
from app.db.errors import commit_unique
from app.exceptions.customError import CustomError
from app.models import Account, Branch, Company
from app.models.account import MANAGER, OWNER
from app.schemas.account import ManagerCreate, ManagerUpdate, Signup

EMAIL_IN_USE = "Email already registered"


def get_account_by_email(db: Session, email: str):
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


def authenticate(db: Session, email: str, password: str):
    account = get_account_by_email(db, email)
    if not verify_password(password, account.hashed_password if account else None):
        raise CustomError(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")
    if not account.is_active:
        raise CustomError(status.HTTP_403_FORBIDDEN, "This account is disabled")
    if settings.mail_enabled and not account.is_verified:
        raise CustomError(status.HTTP_403_FORBIDDEN, "Email not verified")
    return account

def create_company_with_owner(db: Session, data: Signup):
    _check_email_is_free(db, data.email)
    owner = Account(email=data.email, hashed_password=hash_password(data.password), role=OWNER, company=Company(name=data.company_name))
    db.add(owner)
    commit_unique(db, EMAIL_IN_USE)
    return owner

def verify_email(db: Session, token: str):
    claims = read_token(token, VERIFY_EMAIL)
    account = db.get(Account, int(claims["sub"])) if claims else None
    if not account or account.email != claims.get("email"):
        raise CustomError(status.HTTP_400_BAD_REQUEST, "Invalid or expired token")
    account.is_verified = True
    db.commit()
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
    db.commit()
    return account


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
        company_id=owner.company_id, branch_id=data.branch_id, must_change_password=True,
    )
    db.add(manager)
    commit_unique(db, EMAIL_IN_USE)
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
    db.commit()
    return manager

def reset_manager_password(db: Session, owner: Account, manager_id: int):
    manager = _get_manager(db, owner, manager_id)
    password = temporary_password()
    set_password(manager, password, must_change=True)
    db.commit()
    return manager, password

def delete_manager(db: Session, owner: Account, manager_id: int):
    db.delete(_get_manager(db, owner, manager_id))
    db.commit()
