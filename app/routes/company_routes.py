from fastapi import APIRouter, Response, status
from typing import List

from app.auth.sessions import DB, CurrentAccount, CurrentOwner
from app.crud import company as companies
from app.crud.export import export_company as export
from app.schemas.common import Limit, PathId, Skip
from app.schemas.company import CompanyOut, CompanySettings, CompanySettingsUpdate, CompanyUpdate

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

@router.get("/{company_id}/settings", response_model=CompanySettings)
def get_company_settings(company_id: PathId, account: CurrentAccount, db: DB):
    return companies.get_company(db, account, company_id)

@router.patch("/{company_id}/settings", response_model=CompanySettings)
def update_company_settings(company_id: PathId, settings: CompanySettingsUpdate, owner: CurrentOwner, db: DB):
    return companies.update_settings(db, owner, company_id, settings)

@router.get("/{company_id}/export")
def export_company(company_id: PathId, owner: CurrentOwner, db: DB):
    """Everything the company has, to keep it or to take it elsewhere."""
    companies.get_company(db, owner, company_id)
    return export(db, owner)
