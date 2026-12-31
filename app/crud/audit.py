"""
The record of who did what. Every function that changes something calls `record` before its commit; a test
goes through all the routes to check that none forgets it.
"""
from sqlalchemy import String, cast, or_
from sqlalchemy.orm import Session, joinedload

from app.models import Account, AuditEntry

ABOUT_A_PERSON = ("employee.", "absence.", "request.", "time.", "invitation.")  # their entity_id is the one of the employee


def record(db: Session, account: Account, action: str, entity_id: int | None = None, **data):
    """`data` can have ids, dates and names of fields, but nothing private: see AuditEntry."""
    db.add(AuditEntry(action=action, entity_id=entity_id, data=data, actor=account.role, account_id=account.id, company_id=account.company_id))

def record_as_support(db: Session, company_id: int, action: str, **data):
    """What is done from the server's console (app/cli.py) or by the application itself."""
    db.add(AuditEntry(action=action, data=data, actor="support", company_id=company_id))

def forget_people(db: Session, account: Account, employee_ids):
    """That something was done stays, but not what: their shifts, the hours that they marked, or the days when they were away."""
    ids, entries = set(employee_ids), db.query(AuditEntry).filter(AuditEntry.company_id == account.company_id)
    about = or_(*(AuditEntry.action.startswith(kind) for kind in ABOUT_A_PERSON))
    entries.filter(AuditEntry.entity_id.in_(ids), about).update({"data": {}}, synchronize_session=False)
    # In a shift, or in who covers it, they are only named inside
    naming = or_(AuditEntry.action.startswith("shift."), AuditEntry.action.startswith("cover."))
    found = entries.filter(naming, cast(AuditEntry.data, String).contains('"employee_id"')).with_entities(AuditEntry.id, AuditEntry.data)
    gone = [number for number, data in found if ids & {part.get("employee_id") for part in (data, data.get("before") or {}, data.get("after") or {})}]
    for first in range(0, len(gone), 1000):
        db.query(AuditEntry).filter(AuditEntry.id.in_(gone[first:first + 1000])).update({"data": {}}, synchronize_session=False)

def get_audit(db: Session, owner: Account, skip: int, limit: int):
    query = db.query(AuditEntry).options(joinedload(AuditEntry.account)).filter(AuditEntry.company_id == owner.company_id)
    return query.order_by(AuditEntry.id.desc()).offset(skip).limit(limit).all()
