from pydantic import BaseModel

from app.schemas.common import Email, Id, Name, NewPassword, Text
from app.schemas.company import CompanyOut
from typing import Literal, Optional

class Signup(BaseModel):
    company_name: Name
    email: Email
    password: NewPassword

class Login(BaseModel):
    email: Email
    password: Text

class ChangePassword(BaseModel):
    current_password: Text
    new_password: NewPassword

class VerificationToken(BaseModel):
    token: Text

class ResendVerification(BaseModel):
    email: Email

class AuthConfig(BaseModel):
    signup_enabled: bool
    email_verification: bool

class Token(BaseModel):
    access_token: str
    token_type: str

class Me(BaseModel):
    id: int
    email: str
    role: Literal["owner", "manager"]
    company: CompanyOut
    branch_id: Optional[int]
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
