from sqlalchemy.orm import Session

from app.auth.scope import get_visible_company
from app.models import Account
from app.schemas.company import CompanyUpdate


def get_company(db: Session, account: Account, company_id: int):
    return get_visible_company(db, account, company_id)

def get_companies(account: Account, skip: int, limit: int):
    return [account.company][skip:skip + limit]

def update_company(db: Session, account: Account, company_id: int, company: CompanyUpdate):
    searched_company = get_company(db, account, company_id)
    searched_company.name = company.name
    db.commit()
    return searched_company
