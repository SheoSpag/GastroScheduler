from sqlalchemy.orm import Session

from app.mail.outbox import queue_mail
from app.models import Account, Notification
from app.push import queue_push
from app.utils.clock import utcnow


def notify(db: Session, kind: str, data_by_employee: dict, by_mail: bool = True) -> int:
    """
    Tells those employees who have access: inside the application, on the telephones where they asked for it, and
    by email if they want. It returns how many they are: the others have to be told in another way.
    """
    accounts = db.query(Account).filter(Account.employee_id.in_(data_by_employee), Account.is_active, Account.must_change_password.is_(False)).all()
    for account in accounts:
        data = data_by_employee[account.employee_id]
        db.add(Notification(account_id=account.id, kind=kind, data=data))
        queue_push(db, account, kind, **data)
        if by_mail:
            queue_mail(db, account, kind, **data)
    return len(accounts)

def get_notifications(db: Session, account: Account, skip: int, limit: int):
    return db.query(Notification).filter(Notification.account_id == account.id).order_by(Notification.id.desc()).offset(skip).limit(limit).all()

def read_notifications(db: Session, account: Account):
    db.query(Notification).filter(Notification.account_id == account.id, Notification.read_at.is_(None)).update({"read_at": utcnow()})
    db.commit()

def tell(db: Session, account: Account, kind: str, **data):
    """Somebody who plans. They see everything in the application, so this is only for when it is closed."""
    queue_push(db, account, kind, **data)
    queue_mail(db, account, kind, **data)
