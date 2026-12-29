from fastapi import APIRouter, status, Response
from typing import List

from app.auth.sessions import DB, CurrentAccount
from app.crud import area as areas
from app.schemas.area import AreaCreate, AreaOut, AreaUpdate
from app.schemas.common import Limit, PathId, Skip

router = APIRouter()

@router.get("/", response_model=List[AreaOut])
def get_areas(account: CurrentAccount, db: DB, skip: Skip = 0, limit: Limit = 100):
    return areas.get_areas(db, account, skip, limit) or Response(status_code=status.HTTP_204_NO_CONTENT)

@router.get("/{area_id}", response_model=AreaOut)
def get_area(area_id: PathId, account: CurrentAccount, db: DB):
    return areas.get_area(db, account, area_id)

@router.post("/", response_model=AreaOut, status_code=status.HTTP_201_CREATED)
def create_area(area: AreaCreate, account: CurrentAccount, db: DB):
    return areas.create_area(db, account, area)

@router.patch("/{area_id}", response_model=AreaOut)
def update_area(area_id: PathId, area: AreaUpdate, account: CurrentAccount, db: DB):
    return areas.update_area(db, account, area_id, area)

@router.delete("/{area_id}", response_model=AreaOut)
def delete_area(area_id: PathId, account: CurrentAccount, db: DB):
    return areas.delete_area(db, account, area_id)
