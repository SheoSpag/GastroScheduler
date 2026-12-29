from fastapi import APIRouter, Response, status
from typing import List

from app.auth.sessions import DB, CurrentAccount, CurrentOwner
from app.crud import company as companies
from app.schemas.common import Limit, PathId, Skip
from app.schemas.company import CompanyOut, CompanyUpdate

router = APIRouter()

@router.get("/", response_model=List[CompanyOut])
def get_companies(account: CurrentAccount, skip: Skip = 0, limit: Limit = 100):
    return companies.get_companies(account, skip, limit) or Response(status_code=status.HTTP_204_NO_CONTENT)

@router.get("/{company_id}", response_model=CompanyOut)
def get_company(company_id: PathId, account: CurrentAccount, db: DB):
    return companies.get_company(db, account, company_id)

@router.put("/{company_id}", response_model=CompanyOut)
def update_company(company_id: PathId, company: CompanyUpdate, owner: CurrentOwner, db: DB):
    return companies.update_company(db, owner, company_id, company)
