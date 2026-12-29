from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import TypeAdapter, ValidationError
from typing import Annotated

from app.auth.email_verification import send_verification_email, verification_link
from app.auth.jwt_auth import create_access_token
from app.auth.rate_limit import LoginAttempt, client_address, limit_password_change, limit_resend, limit_signup
from app.auth.sessions import DB, SessionAccount, bearer_token, clear_session_cookie, set_session_cookie
from app.config import settings
from app.crud import account as accounts
from app.exceptions.customError import CustomError
from app.schemas.account import AuthConfig, ChangePassword, Login, Me, ResendVerification, Signup, SignupOut, Token, VerificationToken, VerifiedEmail
from app.schemas.common import Email

# The only routes, with /health and the interface, that do not need an account.
public_router = APIRouter()
router = APIRouter()


def _log_in(db, request: Request, email: str, password: str):
    attempt = LoginAttempt(client_address(request), email)
    account = accounts.authenticate(db, email, password)
    attempt.succeeded()
    return account

def _signup_enabled():
    if not settings.allow_signup:
        raise CustomError(status.HTTP_403_FORBIDDEN, "Sign-up is disabled")


@public_router.get("/config", response_model=AuthConfig)
def get_config():
    return AuthConfig(signup_enabled=settings.allow_signup, email_verification=settings.mail_enabled)

@public_router.post("/signup", response_model=SignupOut, status_code=status.HTTP_201_CREATED, dependencies=[Depends(_signup_enabled)])
def signup(data: Signup, request: Request, response: Response, background: BackgroundTasks, db: DB):
    limit_signup(client_address(request))
    owner = accounts.create_company_with_owner(db, data)
    if settings.mail_enabled:
        background.add_task(send_verification_email, owner.email, verification_link(owner))
    else:
        set_session_cookie(response, owner)
    return {"account": owner, "verification_required": settings.mail_enabled}

@public_router.post("/login", response_model=Me)
def login(data: Login, request: Request, response: Response, db: DB):
    account = _log_in(db, request, data.email, data.password)
    set_session_cookie(response, account)
    return account

@public_router.post("/token", response_model=Token)
def get_token(form: Annotated[OAuth2PasswordRequestForm, Depends()], request: Request, db: DB):
    try:
        email = TypeAdapter(Email).validate_python(form.username.strip())
    except ValidationError:
        email = ""  # nobody has it
    return {"access_token": create_access_token(_log_in(db, request, email, form.password)), "token_type": "bearer"}

@public_router.post("/verify", response_model=VerifiedEmail)
def verify_email(data: VerificationToken, db: DB):
    return {"email": accounts.verify_email(db, data.token).email}

@public_router.post("/resend-verification", status_code=status.HTTP_202_ACCEPTED)
def resend_verification(data: ResendVerification, request: Request, background: BackgroundTasks, db: DB):
    allowed = limit_resend(client_address(request), data.email)
    account = accounts.get_account_by_email(db, data.email)
    if allowed and settings.mail_enabled and account and not account.is_verified:
        background.add_task(send_verification_email, account.email, verification_link(account))
    return {}

@router.get("/me", response_model=Me)
def get_me(account: SessionAccount):
    return account

@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(account: SessionAccount, response: Response, db: DB):
    accounts.end_sessions(account)
    db.commit()
    clear_session_cookie(response)

@router.post("/change-password", response_model=Me)
def change_password(data: ChangePassword, account: SessionAccount, request: Request, response: Response, db: DB):
    succeeded = limit_password_change(account.id)
    account = accounts.change_password(db, account, data.current_password, data.new_password)
    succeeded()
    if bearer_token(request) is None:
        set_session_cookie(response, account)
    return account
