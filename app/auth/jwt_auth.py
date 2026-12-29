from datetime import datetime, timedelta, timezone

import jwt

from app.config import settings
from app.models.account import Account

ALGORITHM = "HS256"
ACCESS = "access"
VERIFY_EMAIL = "verify_email"


def _create_token(purpose: str, minutes: int, **claims) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=minutes)
    return jwt.encode({**claims, "purpose": purpose, "exp": expire}, settings.secret_key, algorithm=ALGORITHM)

def create_access_token(account: Account) -> str:
    return _create_token(ACCESS, settings.session_minutes, sub=str(account.id), version=account.token_version)

def create_email_verification_token(account: Account) -> str:
    return _create_token(VERIFY_EMAIL, settings.email_verification_minutes, sub=str(account.id), email=account.email)

def read_token(token: str, purpose: str) -> dict | None:
    """The claims, or None if the token is not valid for exactly that purpose."""
    try:
        claims = jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM], options={"require": ["exp", "sub"]})
    except jwt.InvalidTokenError:
        return None
    return claims if claims.get("purpose") == purpose else None
