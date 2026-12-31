from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import TypeAdapter, ValidationError
from sqlalchemy import text
from typing import Annotated

from app.auth.jwt_auth import create_access_token
from app.auth.rate_limit import LoginAttempt, client_address, limit_link, limit_password_change, limit_resend, limit_signup
from app.auth.sessions import DB, SessionAccount, bearer_token, clear_session_cookie, set_session_cookie
from app import push
from app.config import settings
from app.db.db import SessionLocal
from app.mail.outbox import queue_mail
from app.crud import account as accounts, portal
from app.exceptions.customError import CustomError
from app.schemas.account import (
    AcceptInvitation, AuthConfig, ChangeEmail, ChangePassword, ForgotPassword, Invitation, LinkToken, Login, Me, NewPasswordWithToken,
    ResendVerification, Signup, SignupOut, Token, VerificationToken, VerifiedEmail,
)
from app.schemas.common import LoginName
from app.schemas.portal import Device, DeviceKeys, PreferencesUpdate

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
    return AuthConfig(
        signup_enabled=settings.allow_signup, email_verification=settings.mail_enabled,
        support_email=settings.support_email or None, push_key=push.public_key(), links=dict(settings.legal_links),
    )

@public_router.post("/signup", response_model=SignupOut, status_code=status.HTTP_201_CREATED, dependencies=[Depends(_signup_enabled)])
def signup(data: Signup, request: Request, response: Response, db: DB):
    limit_signup(client_address(request))
    owner = accounts.create_company_with_owner(db, data)
    if not settings.mail_enabled:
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
        email = TypeAdapter(LoginName).validate_python(form.username)
    except ValidationError:
        email = ""  # nobody has it
    return {"access_token": create_access_token(_log_in(db, request, email, form.password)), "token_type": "bearer"}

@public_router.post("/verify", response_model=VerifiedEmail)
def verify_email(data: VerificationToken, request: Request, db: DB):
    limit_link(client_address(request))
    return {"email": accounts.verify_email(db, data.token, data.password).email}

@public_router.post("/resend-verification", status_code=status.HTTP_202_ACCEPTED)
def resend_verification(data: ResendVerification, request: Request, db: DB):
    allowed = limit_resend(client_address(request), data.email)
    account = accounts.get_account_by_email(db, data.email)
    if allowed and settings.mail_enabled and account and not account.is_verified:
        queue_mail(db, account, "verify_email")
        db.commit()
    return {}

def _ask_for_reset(email: str):
    with SessionLocal() as db:
        accounts.ask_for_password_reset(db, email)

@public_router.post("/forgot-password", status_code=status.HTTP_202_ACCEPTED)
def forgot_password(data: ForgotPassword, request: Request, background: BackgroundTasks, db: DB):
    """It answers the same for any address."""
    db.execute(text("SELECT 1"))  # without a database, whoever asks has to know it now
    if limit_resend(client_address(request), data.email, "reset"):
        background.add_task(_ask_for_reset, data.email)
    return {}

@public_router.post("/reset-password", status_code=status.HTTP_204_NO_CONTENT)
def reset_password(data: NewPasswordWithToken, request: Request, db: DB):
    limit_link(client_address(request))
    accounts.reset_password(db, data.token, data.password)

@public_router.post("/invitation", response_model=Invitation)
def read_invitation(data: LinkToken, request: Request, db: DB):
    limit_link(client_address(request))
    account = accounts.read_invitation(db, data.token)
    return Invitation(login=account.email, name=account.employee_name, company=account.company.name, language=account.language)

@public_router.post("/accept-invitation", response_model=Me)
def accept_invitation(data: AcceptInvitation, request: Request, response: Response, db: DB):
    limit_link(client_address(request))
    account = accounts.accept_invitation(db, data.token, data.password, data.language)
    set_session_cookie(response, account)
    return account

@public_router.post("/confirm-email", response_model=VerifiedEmail)
def confirm_email_change(data: VerificationToken, request: Request, db: DB):
    limit_link(client_address(request))
    return {"email": accounts.confirm_email_change(db, data.token, data.password).email}

@router.get("/me", response_model=Me)
def get_me(account: SessionAccount):
    return account

@router.post("/tour-seen", response_model=Me)
def finish_tour(account: SessionAccount, db: DB):
    """The short tour of the app does not appear again by itself."""
    accounts.finish_tour(db, account)
    return account

@router.patch("/preferences", response_model=Me)
def update_preferences(data: PreferencesUpdate, account: SessionAccount, db: DB):
    """The language and the emails, of anybody."""
    return portal.update_preferences(db, account, data)

@router.post("/push", status_code=status.HTTP_204_NO_CONTENT)
def add_device(data: DeviceKeys, account: SessionAccount, db: DB):
    """This browser wants to get the notices also when the application is closed."""
    if not settings.vapid_private_key:
        raise CustomError(status.HTTP_409_CONFLICT, "Notices for telephones are not in use")
    push.subscribe(db, account, data.endpoint, data.public_key, data.secret)
    db.commit()

@router.post("/push/remove", status_code=status.HTTP_204_NO_CONTENT)
def remove_device(data: Device, account: SessionAccount, db: DB):
    push.unsubscribe(db, account, data.endpoint)
    db.commit()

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

@router.post("/change-email", status_code=status.HTTP_202_ACCEPTED)
def change_email(data: ChangeEmail, account: SessionAccount, request: Request, db: DB):
    succeeded = limit_password_change(account.id)
    limit_resend(client_address(request), data.new_email, "change", tell=True)
    accounts.ask_for_email_change(db, account, data.new_email, data.password)
    succeeded()
    return {}

@router.post("/resend-my-verification", status_code=status.HTTP_202_ACCEPTED)
def resend_my_verification(account: SessionAccount, request: Request, db: DB):
    """For employees, who can log in before verifying their address."""
    limit_resend(client_address(request), account.email, tell=True)
    if not account.is_verified:
        queue_mail(db, account, "verify_email")
        db.commit()
    return {}
