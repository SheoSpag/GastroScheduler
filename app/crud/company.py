from fastapi import status
from sqlalchemy.orm import Session

from app.auth.scope import get_visible_company, lock_row
from app.crud.audit import record
from app.exceptions.customError import CustomError
from app.models import Account
from app.schemas.company import CompanySettingsUpdate, CompanyUpdate


def get_company(db: Session, account: Account, company_id: int):
    return get_visible_company(db, account, company_id)

def get_companies(account: Account, skip: int, limit: int):
    return [account.company][skip:skip + limit]

def update_company(db: Session, account: Account, company_id: int, company: CompanyUpdate):
    searched_company = get_company(db, account, company_id)
    searched_company.name = company.name
    record(db, account, "company.updated", company_id, fields=["name"])
    db.commit()
    return searched_company

def change_settings(db: Session, account: Account, company_id: int, settings: CompanySettingsUpdate):
    """Without its commit, for whoever changes them together with other things."""
    company = lock_row(db, get_company(db, account, company_id))
    # Only how long things are kept can be cleared with null
    update_data = {key: value for key, value in settings.model_dump(exclude_unset=True).items() if value is not None or key == "retention_months"}
    before = {key: getattr(company, key) for key in update_data}
    for key, value in update_data.items():
        setattr(company, key, value)
    if company.min_shift_minutes > company.max_shift_minutes:
        raise CustomError(status.HTTP_422_UNPROCESSABLE_CONTENT, "The shortest shift cannot be longer than the longest one")
    record(db, account, "company.settings_updated", company_id, before=before, after=update_data)
    return company

def update_settings(db: Session, account: Account, company_id: int, settings: CompanySettingsUpdate):
    company = change_settings(db, account, company_id, settings)
    db.commit()
    return company
