"""
What is done without anyone waiting for it, in two threads of the server. One sends the emails and, every hour,
closes what was forgotten and deletes what must not be kept. The other sends the notices to the telephones, so that
a company that takes long to accept them does not keep anybody waiting for the email with their new password.

Emails are taken with a short transaction and sent outside it, so a crash can only repeat one, never lose
it. Several processes could run this at once: rows are locked while they are taken and cleaning needs a
lock that only one can have.
"""
import logging
from datetime import timedelta
from threading import Event, Thread, current_thread
from time import monotonic

from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.auth.jwt_auth import INVITATION_DAYS
from app import push
from app.config import settings
from app.db.db import SessionLocal
from app.mail.messages import ABOUT_THE_ACCOUNT, render, render_notice
from app.mail.providers import MailError, send
from app.models import Account, AssistantUsage, AuditEntry, Branch, Company, CoverRequest, Employee, Lock, Mail, Notification, Push, PushSubscription, ScheduleVersion, SetupGuide, Shift, TimeEntry, TimeOffRequest
from app.models.account import EMPLOYEE, OWNER
from app.utils.clock import today, utcnow

logger = logging.getLogger(__name__)

RETRIES = [timedelta(minutes=minutes) for minutes in (1, 5, 30, 120, 360)]
PUSH_RETRIES = [timedelta(seconds=30), timedelta(minutes=3), timedelta(minutes=15)]
PUSH_STALE = timedelta(hours=6)
CHAT_DAYS = 7
MIN_TIME_MONTHS = 24  # how long the law asks to keep the hours that somebody worked (in Germany, MiLoG 17 and ArbZG 16)
STALE = timedelta(hours=24)  # after restoring a backup, what was waiting then is not sent
BATCH = 20
EVERY = 30  # seconds
CLEAN_EVERY = 60 * 60
CLEAN_KEY = 7_406_120_002  # any number, always the same

_stop = Event()
_threads = {}  # name -> [what wakes it up, when it last finished a round]


def _beat():
    """This thread goes on, however slow what it is waiting for."""
    if state := _threads.get(current_thread().name):
        state[1] = monotonic()

def wake():
    for work, _ in list(_threads.values()):
        work.set()

def deliver_pending():
    """Everything that is due. The threads do each half on their own; this is what the tests call."""
    deliver_pushes()
    deliver_mails()

def deliver_mails():
    while ids := _take():
        for mail_id in ids:
            _beat()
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

def deliver_pushes():
    while ids := _take_pushes():
        for push_id in ids:
            _beat()
            try:
                _deliver_push(push_id)
            except OperationalError:
                raise
            except Exception:
                logger.exception("The notice %s could not be made", push_id)

def _take_pushes() -> list:
    with SessionLocal() as db:
        due = db.query(Push).filter(Push.next_attempt_at <= utcnow()).order_by(Push.id).limit(BATCH).with_for_update(skip_locked=True).all()
        for item in due:
            item.attempts += 1
            item.next_attempt_at = utcnow() + PUSH_RETRIES[min(item.attempts, len(PUSH_RETRIES)) - 1]
        ids = [item.id for item in due if item.attempts <= len(PUSH_RETRIES)]
        for item in due:
            if item.attempts > len(PUSH_RETRIES):
                db.delete(item)
        db.commit()
        return ids

def _deliver_push(push_id: int):
    """It is only deleted once it is sent, or when there is nobody who wants it."""
    with SessionLocal() as db:
        item = db.get(Push, push_id)
        if not item:
            return
        subscription, account, notice = item.subscription, item.subscription.account, None
        where, subscription_id = (subscription.endpoint, subscription.public_key, subscription.secret), subscription.id
        if item.created_at > utcnow() - PUSH_STALE and account.is_active and not account.must_change_password and not account.company.is_suspended and settings.vapid_private_key:
            notice = render_notice(item.kind, account, item.data)
    gone = False
    if notice:
        try:
            push.send(*where, notice)
        except push.Gone:
            gone = True
        except push.PushError as e:
            logger.error("The notice %s was not sent: %s", push_id, e)
            return  # it waits for its next attempt
    with SessionLocal() as db:
        if gone:
            db.query(PushSubscription).filter(PushSubscription.id == subscription_id).delete(synchronize_session=False)
        db.query(Push).filter(Push.id == push_id).delete(synchronize_session=False)
        db.commit()


def _is_wanted(mail: Mail) -> bool:
    account = mail.account
    if mail.created_at < utcnow() - STALE or not account.is_active or account.company.is_suspended:
        return False
    if mail.kind in ABOUT_THE_ACCOUNT:
        return True
    return account.is_verified and account.email_notifications


def _close_what_was_forgotten():
    from app.crud import clock, cover  # they ask for emails, and those need this module
    with SessionLocal() as db:
        clock.close_forgotten(db)
        cover.close_stale(db)
        db.commit()

def clean():
    _close_what_was_forgotten()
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
    # Never less than what the law asks, however little the company wants to keep.
    worked_limit = min(limit, today(company) - timedelta(days=round(MIN_TIME_MONTHS * 30.44)))
    for query in (
        db.query(TimeEntry).filter(TimeEntry.branch_id.in_(branches), TimeEntry.date < worked_limit),
        db.query(CoverRequest).filter(CoverRequest.branch_id.in_(branches), CoverRequest.date < limit),
        db.query(Shift).filter(Shift.employee_id.in_(employees), Shift.date < limit),
        db.query(Lock).filter(Lock.employee_id.in_(employees), Lock.locked_date < limit),
        db.query(TimeOffRequest).filter(TimeOffRequest.employee_id.in_(employees), TimeOffRequest.last_date < limit),
        db.query(ScheduleVersion).filter(ScheduleVersion.branch_id.in_(branches), ScheduleVersion.week_start < limit - timedelta(days=7)),
    ):
        query.delete(synchronize_session=False)


def _run(name: str, deliver, cleans: bool):
    state, next_clean = _threads[name], 0
    work = state[0]
    while not _stop.is_set():
        work.clear()
        try:
            deliver()
            if cleans and monotonic() >= next_clean:
                clean()
                next_clean = monotonic() + CLEAN_EVERY
        except Exception:
            # The database may be restarting. The next round tries again.
            logger.exception("The background work failed")
        _beat()
        work.wait(EVERY)

def start():
    _stop.clear()
    jobs = {"worker": (deliver_mails, True), "worker-push": (deliver_pushes, False)}
    _threads.update({name: [Event(), monotonic()] for name in jobs})
    threads = [Thread(target=_run, name=name, args=(name, *job), daemon=True) for name, job in jobs.items()]
    for thread in threads:
        thread.start()
    return threads

def stop(threads):
    _stop.set()
    wake()
    until = monotonic() + 20
    for thread in threads:
        thread.join(timeout=max(0, until - monotonic()))
    _threads.clear()

def is_healthy(db: Session) -> bool:
    """False if a thread stopped, or if there are emails that should have gone out long ago."""
    if any(monotonic() - beat > 15 * 60 for _, beat in list(_threads.values())):
        return False
    late = utcnow() - timedelta(hours=1)
    return not db.query(Mail.id).filter(Mail.status == "pending", Mail.attempts > 2, Mail.created_at < late).first()
