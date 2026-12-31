"""Who is making the request. Browsers use an HttpOnly cookie and API clients the Authorization header."""
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import Depends, Request, Response, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session, joinedload

from app.auth.jwt_auth import ACCESS, create_access_token, read_token, session_minutes
from app.auth.scope import forbidden
from app.config import settings
from app.db.db import get_db
from app.exceptions.customError import CustomError
from app.utils.clock import today
from app.models.account import EMPLOYEE, OWNER, Account

TOKEN_PATH = "/auth/token"
SAFE_METHODS = ("GET", "HEAD", "OPTIONS")

# The connection goes back to the pool before the answer is sent.
DB = Annotated[Session, Depends(get_db, scope="function")]

# Only for the Authorize button of /docs. It reads the token below, in bearer_token.
documented_scheme = OAuth2PasswordBearer(tokenUrl=TOKEN_PATH, auto_error=False)


def cookie_name() -> str:
    return "__Host-gs_session" if settings.production else "gs_session"

def set_session_cookie(response: Response, account: Account):
    response.set_cookie(
        cookie_name(), create_access_token(account), max_age=session_minutes(account) * 60,
        path="/", httponly=True, samesite="lax", secure=settings.production,
    )

def clear_session_cookie(response: Response):
    response.delete_cookie(cookie_name(), path="/", httponly=True, samesite="lax", secure=settings.production)

def bearer_token(request: Request) -> str | None:
    """None if there is no Bearer header. If there is one, even if it is empty, the cookie does not count."""
    scheme, _, token = request.headers.get("authorization", "").strip().partition(" ")
    return token.strip() if scheme.lower() == "bearer" else None


def check_csrf(request: Request):
    """
    Another site can make the browser send the cookie, but not this header without permission (CORS).
    /auth/token neither uses nor sets the cookie.
    """
    if request.method in SAFE_METHODS or request.scope["path"] == TOKEN_PATH or bearer_token(request) is not None:
        return
    origin = request.headers.get("origin")
    if settings.production:
        same_origin = origin == settings.public_base_url
    else:
        same_origin = origin is not None and urlsplit(origin).netloc == request.headers.get("host")
    if request.headers.get("x-requested-with") != "GastroScheduler" or (origin is not None and not same_origin):
        raise CustomError(status.HTTP_403_FORBIDDEN, "Request blocked by the CSRF protection")


def not_authenticated():
    return CustomError(status.HTTP_401_UNAUTHORIZED, "Not authenticated", {"WWW-Authenticate": "Bearer"})

def get_session_account(request: Request, db: DB, _: Annotated[str | None, Depends(documented_scheme)]) -> Account:
    """Only for what can be done before changing a temporary password. Everything else uses get_account."""
    token = bearer_token(request)
    if token is None:
        token = request.cookies.get(cookie_name(), "")
    claims = read_token(token, ACCESS)
    account = db.get(Account, int(claims["sub"]), options=[joinedload(Account.company)]) if claims else None
    if not account or not account.is_active or account.token_version != claims.get("version"):
        raise not_authenticated()
    if account.company.is_suspended:
        raise suspended()
    return account

def suspended():
    return CustomError(status.HTTP_403_FORBIDDEN, "This company is suspended. Contact support")

def _ready(account: Account) -> Account:
    if account.must_change_password:
        raise CustomError(status.HTTP_403_FORBIDDEN, "You must change your password first")
    return account

def get_account(account: Annotated[Account, Depends(get_session_account)]) -> Account:
    """Whoever plans. Employees have their own routes, under /me."""
    if account.role == EMPLOYEE:
        raise forbidden()
    return _ready(account)

def get_employee_account(account: Annotated[Account, Depends(get_session_account)]) -> Account:
    if account.role != EMPLOYEE:
        raise forbidden()
    return _ready(account)

def get_owner(account: Annotated[Account, Depends(get_account)]) -> Account:
    if account.role != OWNER:
        raise forbidden()
    return account


def check_can_write(request: Request, account: Annotated[Account, Depends(get_session_account)]):
    """
    When the subscription ends nothing is lost: it can be read and exported, people can still be erased, and hours
    go on being marked and corrected, because the law asks for them.
    """
    if request.method in SAFE_METHODS or not is_read_only(account.company):
        return
    route = request.scope.get("route")
    if getattr(route, "name", "") not in ALWAYS_ALLOWED:
        raise CustomError(status.HTTP_403_FORBIDDEN, "The subscription has ended: nothing can be changed until it is renewed")

ALWAYS_ALLOWED = ("delete_employee", "remove_employee_access", "delete_branch", "delete_manager", "read_notifications", "update_preferences", "start_work", "end_work", "start_break", "end_break", "create_time", "update_time")

def is_read_only(company) -> bool:
    return company.subscription != "none" and company.paid_until is not None and company.paid_until < today(company)


SessionAccount = Annotated[Account, Depends(get_session_account)]
CurrentAccount = Annotated[Account, Depends(get_account)]
CurrentOwner = Annotated[Account, Depends(get_owner)]
CurrentEmployee = Annotated[Account, Depends(get_employee_account)]
