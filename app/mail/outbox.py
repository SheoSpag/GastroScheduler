"""Emails waiting to be sent. Asking for one is part of the change that causes it: both are saved, or neither."""
from sqlalchemy import event
from sqlalchemy.orm import Session

from app import worker
from app.config import settings
from app.models import Account, Mail


def queue_mail(db: Session, account: Account, kind: str, to_email: str | None = None, **data):
    if settings.mail_enabled and (to_email or account.has_email):
        db.add(Mail(kind=kind, data=data, to_email=to_email, account=account))
        db.info["mail"] = True


@event.listens_for(Session, "after_commit")
def _send_what_was_saved(db):
    if db.info.pop("mail", False):
        worker.wake()

@event.listens_for(Session, "after_rollback")
def _forget_it(db):
    db.info.pop("mail", None)
