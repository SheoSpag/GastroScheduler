from fastapi import APIRouter, BackgroundTasks, status
from typing import List

from app.auth.email_verification import send_verification_email, verification_link
from app.auth.rate_limit import limit_manager_email
from app.auth.sessions import DB, CurrentOwner
from app.config import settings
from app.crud import account as accounts
from app.schemas.account import ManagerCreate, ManagerOut, ManagerPassword, ManagerUpdate
from app.schemas.common import Limit, PathId, Skip

router = APIRouter()

@router.get("/", response_model=List[ManagerOut])
def get_managers(owner: CurrentOwner, db: DB, skip: Skip = 0, limit: Limit = 100):
    return accounts.get_managers(db, owner, skip, limit)

@router.post("/", response_model=ManagerPassword, status_code=status.HTTP_201_CREATED)
def create_manager(data: ManagerCreate, owner: CurrentOwner, background: BackgroundTasks, db: DB):
    if settings.mail_enabled:
        limit_manager_email(owner.company_id, data.email)
    manager, password = accounts.create_manager(db, owner, data)
    if settings.mail_enabled:
        background.add_task(send_verification_email, manager.email, verification_link(manager))
    return {"manager": manager, "temporary_password": password}

@router.patch("/{manager_id}", response_model=ManagerOut)
def update_manager(manager_id: PathId, data: ManagerUpdate, owner: CurrentOwner, db: DB):
    return accounts.update_manager(db, owner, manager_id, data)

@router.post("/{manager_id}/reset-password", response_model=ManagerPassword)
def reset_manager_password(manager_id: PathId, owner: CurrentOwner, db: DB):
    manager, password = accounts.reset_manager_password(db, owner, manager_id)
    return {"manager": manager, "temporary_password": password}

@router.delete("/{manager_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_manager(manager_id: PathId, owner: CurrentOwner, db: DB):
    accounts.delete_manager(db, owner, manager_id)
