from fastapi import APIRouter, status, Response
from typing import List

from app.auth.sessions import DB, CurrentAccount
from app.crud import lock as locks
from app.schemas.common import Limit, PathId, Skip
from app.schemas.lock import LockCreate, LockOut, LockUpdate

router = APIRouter()

@router.post("/", response_model=LockOut, status_code=status.HTTP_201_CREATED)
def create_lock(lock: LockCreate, account: CurrentAccount, db: DB):
    return locks.create_lock(db, account, lock)

@router.get("/{lock_id}", response_model=LockOut)
def get_lock(lock_id: PathId, account: CurrentAccount, db: DB):
    return locks.get_lock(db, account, lock_id)

@router.get("/", response_model=List[LockOut])
def get_all_locks(account: CurrentAccount, db: DB, skip: Skip = 0, limit: Limit = 100):
    return locks.get_all_locks(db, account, skip, limit) or Response(status_code=status.HTTP_204_NO_CONTENT)

@router.patch("/{lock_id}", response_model=LockOut)
def update_lock(lock_id: PathId, lock: LockUpdate, account: CurrentAccount, db: DB):
    return locks.update_lock(db, account, lock_id, lock)

@router.delete("/{lock_id}", response_model=LockOut)
def delete_lock(lock_id: PathId, account: CurrentAccount, db: DB):
    return locks.delete_lock(db, account, lock_id)
