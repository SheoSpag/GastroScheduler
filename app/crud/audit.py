"""
The record of who did what. Every function that changes something calls `record` before its commit; a test
goes through all the routes to check that none forgets it.
"""
from sqlalchemy.orm import Session, joinedload

from app.models import Account, AuditEntry


def record(db: Session, account: Account, action: str, entity_id: int | None = None, **data):
    """`data` can have ids, dates and names of fields, but nothing private: see AuditEntry."""
    db.add(AuditEntry(action=action, entity_id=entity_id, data=data, actor=account.role, account_id=account.id, company_id=account.company_id))

def record_as_support(db: Session, company_id: int, action: str, **data):
    """What is done from the server's console (app/cli.py) or by the application itself."""
    db.add(AuditEntry(action=action, data=data, actor="support", company_id=company_id))

def get_audit(db: Session, owner: Account, skip: int, limit: int):
    query = db.query(AuditEntry).options(joinedload(AuditEntry.account)).filter(AuditEntry.company_id == owner.company_id)
    return query.order_by(AuditEntry.id.desc()).offset(skip).limit(limit).all()
