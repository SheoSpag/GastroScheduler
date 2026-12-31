from pydantic import BaseModel

from app.schemas.common import Currency, Email, Id, Language, LoginName, Name, NewPassword, Text, TimeZone
from app.schemas.company import CompanyOut, CompanySettings
from typing import Literal, Optional

class Signup(BaseModel):
    company_name: Name
    email: Email
    password: NewPassword
    time_zone: TimeZone = "Europe/Berlin"
    currency: Currency = "EUR"
    language: Language = "es"

class Login(BaseModel):
    email: LoginName
    password: Text

class ChangePassword(BaseModel):
    current_password: Text
    new_password: NewPassword

class VerificationToken(BaseModel):
    token: Text
    password: Text

class LinkToken(BaseModel):
    token: Text

class NewPasswordWithToken(BaseModel):
    token: Text
    password: NewPassword

class AcceptInvitation(NewPasswordWithToken):
    language: Language = "es"

class Invitation(BaseModel):
    login: str
    name: str
    company: str
    language: str

class ForgotPassword(BaseModel):
    email: LoginName

class ChangeEmail(BaseModel):
    new_email: Email
    password: Text

class InviteEmployee(BaseModel):
    email: Optional[Email] = None
    language: Language = "es"

class InvitedEmployee(BaseModel):
    login: str
    sent: bool
    link: Optional[str]  # to hand over, if it could not be sent by email

class ResendVerification(BaseModel):
    email: Email

class AuthConfig(BaseModel):
    signup_enabled: bool
    email_verification: bool
    support_email: Optional[str] = None
    push_key: Optional[str] = None  # to accept notices in a browser, if they are in use
    links: dict[str, str] = {}  # what the law asks to publish: privacy, imprint and terms

class Token(BaseModel):
    access_token: str
    token_type: str

class Me(BaseModel):
    id: int
    email: str
    role: Literal["owner", "manager", "employee"]
    company: CompanyOut
    settings: Optional[CompanySettings]  # only for whoever plans
    time_zone: str  # of the company
    branch_id: Optional[int]
    employee_id: Optional[int]
    employee_name: Optional[str]
    clock_enabled: bool  # an employee, in a branch that uses the time clock
    tour_pending: bool
    language: str
    email_notifications: bool
    must_change_password: bool
    is_verified: bool

    model_config = {"from_attributes": True}

class SignupOut(BaseModel):
    account: Me
    verification_required: bool

class VerifiedEmail(BaseModel):
    email: str

class ManagerCreate(BaseModel):
    email: Email
    branch_id: Id

class ManagerUpdate(BaseModel):
    branch_id: Optional[Id] = None
    is_active: Optional[bool] = None

class ManagerOut(BaseModel):
    id: int
    email: str
    branch_id: int
    is_active: bool
    must_change_password: bool
    is_verified: bool

    model_config = {"from_attributes": True}

class ManagerPassword(BaseModel):
    manager: ManagerOut
    temporary_password: str
