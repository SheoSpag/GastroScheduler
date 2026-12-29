import hmac
from datetime import datetime, timedelta, timezone

import jwt

from app.config import settings
from app.models.account import EMPLOYEE, Account

ALGORITHM = "HS256"
ACCESS = "access"
VERIFY_EMAIL = "verify_email"
RESET_PASSWORD = "reset_password"
INVITATION = "invitation"
CHANGE_EMAIL = "change_email"

RESET_MINUTES = 60
INVITATION_DAYS = 7


def _create_token(purpose: str, minutes: int, **claims) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=minutes)
    return jwt.encode({**claims, "purpose": purpose, "exp": expire}, settings.secret_key, algorithm=ALGORITHM)

def session_minutes(account: Account) -> int:
    """Employees look at their shifts from their own phone; the others handle the data of many people."""
    return settings.employee_session_days * 24 * 60 if account.role == EMPLOYEE else settings.session_minutes

def create_access_token(account: Account) -> str:
    return _create_token(ACCESS, session_minutes(account), sub=str(account.id), version=account.token_version)

def create_email_verification_token(account: Account) -> str:
    return _create_token(VERIFY_EMAIL, settings.email_verification_minutes, sub=str(account.id), email=account.email)

def password_mark(account: Account) -> str:
    """
    Changes with the password and the email. The links that change the password carry it, so they work only
    once, and unlike token_version it does not change when someone logs out.
    """
    return hmac.new(settings.secret_key.encode(), f"{account.hashed_password}|{account.email}".encode(), "sha256").hexdigest()[:32]

def create_reset_token(account: Account) -> str:
    return _create_token(RESET_PASSWORD, RESET_MINUTES, sub=str(account.id), mark=password_mark(account))

def create_invitation_token(account: Account, by: str = "mail") -> str:
    """`by` is "link" if whoever invites hands it over: then it does not prove that the email is theirs."""
    return _create_token(INVITATION, INVITATION_DAYS * 24 * 60, sub=str(account.id), mark=password_mark(account), by=by)

def create_change_email_token(account: Account, new_email: str) -> str:
    return _create_token(CHANGE_EMAIL, RESET_MINUTES, sub=str(account.id), mark=password_mark(account), email=new_email)

def read_token(token: str, purpose: str) -> dict | None:
    """The claims, or None if the token is not valid for exactly that purpose."""
    try:
        claims = jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM], options={"require": ["exp", "sub"]})
    except jwt.InvalidTokenError:
        return None
    return claims if claims.get("purpose") == purpose else None
