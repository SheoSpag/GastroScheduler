"""
What is done without anyone waiting for it, in a thread of the server: sending emails and, every hour,
deleting what must not be kept.

Emails are taken with a short transaction and sent outside it, so a crash can only repeat one, never lose
it. Several processes could run this at once: rows are locked while they are taken and cleaning needs a
lock that only one can have.
"""
import logging
from datetime import timedelta
from threading import Event, Thread
from time import monotonic

from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.auth.jwt_auth import INVITATION_DAYS
from app.config import settings
from app.db.db import SessionLocal
from app.mail.messages import ABOUT_THE_ACCOUNT, render
from app.mail.providers import MailError, send
from app.models import Account, AssistantUsage, AuditEntry, Branch, Company, Employee, Lock, Mail, Notification, ScheduleVersion, SetupGuide, Shift, TimeOffRequest
from app.models.account import EMPLOYEE, OWNER
from app.utils.clock import today, utcnow

logger = logging.getLogger(__name__)

RETRIES = [timedelta(minutes=minutes) for minutes in (1, 5, 30, 120, 360)]
CHAT_DAYS = 7
STALE = timedelta(hours=24)  # after restoring a backup, what was waiting then is not sent
BATCH = 20
EVERY = 30  # seconds
CLEAN_EVERY = 60 * 60
CLEAN_KEY = 7_406_120_002  # any number, always the same

_work = Event()
_stop = Event()
_last_beat = None


def wake():
    _work.set()

def deliver_pending():
    """Sends everything that is due. It is also what the tests call."""
    while ids := _take():
        for mail_id in ids:
            try:
                _deliver(mail_id)
            except OperationalError:
                raise  # without a database there is nothing to do with the others either
            except Exception:
                # Only this one: the others are of other people. It stays waiting, with its attempts counted.
                logger.exception("The email %s could not be made", mail_id)
                _note_that_it_failed(mail_id)

def _take() -> list:
    with SessionLocal() as db:
        due = db.query(Mail).filter(Mail.status == "pending", Mail.next_attempt_at <= utcnow())
        # Someone is waiting for the ones about their account, and an announcement can be hundreds.
        mails = due.order_by(Mail.kind.not_in(ABOUT_THE_ACCOUNT), Mail.id).limit(BATCH).with_for_update(skip_locked=True).all()
        for mail in mails:
            mail.attempts += 1
            mail.next_attempt_at = utcnow() + RETRIES[min(mail.attempts, len(RETRIES)) - 1]
        ids = [mail.id for mail in mails]
        db.commit()
        return ids

def _deliver(mail_id: int):
    with SessionLocal() as db:
        mail = db.get(Mail, mail_id)
        if not mail:
            return
        kind, attempts, to_email, account_id = mail.kind, mail.attempts, mail.to_email or mail.account.email, None if mail.to_email else mail.account_id
        content = render(kind, mail.account, mail.data) if _is_wanted(mail) else None
    # Without a connection to the database while the provider answers.
    status = "sent" if content else "dropped"
    if content:
        try:
            send(to_email, *content)
        except MailError as e:
            status = "failed" if attempts > len(RETRIES) else "pending"
            logger.error("The email %s (%s) was not sent, attempt %s: %s", mail_id, kind, attempts, e)
    with SessionLocal() as db:
        if account_id and status != "dropped":
            db.query(Account).filter(Account.id == account_id).update({"mail_failed": status != "sent"})
        if status != "pending":
            _finish(db, mail_id, status)
        db.commit()

def _finish(db: Session, mail_id: int, status: str):
    db.query(Mail).filter(Mail.id == mail_id).update({"status": status, "data": {}, "to_email": None})

def _note_that_it_failed(mail_id: int):
    with SessionLocal() as db:
        mail = db.get(Mail, mail_id)
        if not mail:
            return
        if not mail.to_email:
            db.query(Account).filter(Account.id == mail.account_id).update({"mail_failed": True})
        if mail.attempts > len(RETRIES):
            _finish(db, mail_id, "failed")
        db.commit()

def _is_wanted(mail: Mail) -> bool:
    account = mail.account
    if mail.created_at < utcnow() - STALE or not account.is_active or account.company.is_suspended:
        return False
    if mail.kind in ABOUT_THE_ACCOUNT:
        return True
    return account.is_verified and account.email_notifications


def clean():
    with SessionLocal() as db:
        if db.get_bind().dialect.name == "postgresql" and not db.execute(text("SELECT pg_try_advisory_xact_lock(:key)"), {"key": CLEAN_KEY}).scalar():
            return
        now = utcnow()
        for model, moment, days in ((Mail, Mail.created_at, 30), (Notification, Notification.created_at, 180), (AuditEntry, AuditEntry.created_at, 730), (AssistantUsage, AssistantUsage.created_at, 90)):
            db.query(model).filter(moment < now - timedelta(days=days)).delete(synchronize_session=False)
        # The chat of a guide that was left halfway. Its answers stay, to go on later.
        db.query(SetupGuide).filter(SetupGuide.updated_at < now - timedelta(days=CHAT_DAYS)).update({"messages": []}, synchronize_session=False)
        if settings.mail_enabled:
            _delete_abandoned_companies(db, now)
        _delete_expired_invitations(db, now)
        for company in db.query(Company).filter(Company.retention_months.is_not(None)):
            _apply_retention(db, company)
        db.commit()

def _delete_abandoned_companies(db: Session, now):
    """Someone signed up and never verified the address, which may not even be theirs: it must be free again."""
    abandoned = (
        db.query(Company.id).join(Account, Account.company_id == Company.id)
        .filter(Account.role == OWNER, Account.is_verified.is_(False), Account.created_at < now - timedelta(hours=48))
        .filter(Company.id.not_in(db.query(Branch.company_id)))
        .filter(Company.id.not_in(db.query(Account.company_id).filter(Account.is_verified)))
    )
    ids = [row.id for row in abandoned]
    if ids:
        db.query(Company).filter(Company.id.in_(ids)).delete(synchronize_session=False)
        logger.info("%s sign-ups that were never verified were deleted", len(ids))

def _delete_expired_invitations(db: Session, now):
    """Nobody chose a password and the link does not work any more. The address may be needed by another company, or be of someone else."""
    waiting = db.query(Account).filter(Account.role == EMPLOYEE, Account.must_change_password, Account.is_verified.is_(False), Account.email.contains("@"))
    waiting.filter(Account.created_at < now - timedelta(days=INVITATION_DAYS + 1)).delete(synchronize_session=False)

def _apply_retention(db: Session, company: Company):
    limit = today(company) - timedelta(days=round(company.retention_months * 30.44))
    branches = db.query(Branch.id).filter(Branch.company_id == company.id)
    employees = db.query(Employee.id).filter(Employee.branch_id.in_(branches))
    for query in (
        db.query(Shift).filter(Shift.employee_id.in_(employees), Shift.date < limit),
        db.query(Lock).filter(Lock.employee_id.in_(employees), Lock.locked_date < limit),
        db.query(TimeOffRequest).filter(TimeOffRequest.employee_id.in_(employees), TimeOffRequest.last_date < limit),
        db.query(ScheduleVersion).filter(ScheduleVersion.branch_id.in_(branches), ScheduleVersion.week_start < limit - timedelta(days=7)),
    ):
        query.delete(synchronize_session=False)


def _run():
    global _last_beat
    next_clean = 0
    while not _stop.is_set():
        _work.clear()
        try:
            deliver_pending()
            if monotonic() >= next_clean:
                clean()
                next_clean = monotonic() + CLEAN_EVERY
        except Exception:
            # The database may be restarting. The next round tries again.
            logger.exception("The background work failed")
        _last_beat = monotonic()
        _work.wait(EVERY)

def start():
    global _last_beat
    _stop.clear()
    _last_beat = monotonic()
    thread = Thread(target=_run, name="worker", daemon=True)
    thread.start()
    return thread

def stop(thread):
    _stop.set()
    _work.set()
    thread.join(timeout=20)

def is_healthy(db: Session) -> bool:
    """False if the thread stopped, or if there are emails that should have gone out long ago."""
    if settings.run_worker and _last_beat is not None and monotonic() - _last_beat > 15 * 60:
        return False
    late = utcnow() - timedelta(hours=1)
    return not db.query(Mail.id).filter(Mail.status == "pending", Mail.attempts > 2, Mail.created_at < late).first()
