"""Emails that wait, fail and are repeated, what is deleted with time, and SMTP with a real connection."""
import socketserver
from datetime import date, timedelta
from threading import Thread

import pytest
import requests

from app import alerts, worker
from app.config import settings
from app.mail import providers
from app.mail.messages import TEXTS, render
from app.mail.outbox import queue_mail
from app.models import Account, AuditEntry, Branch, Company, Employee, Lock, Mail, Notification
from app.utils.clock import utcnow
from tests.conftest import PASSWORD, add_account


@pytest.fixture
def account(db):
    db.add(Company(name="Bar", branches=[Branch(address="Street 1", employees=[Employee(name="Ana", monthly_hours=100)])]))
    db.commit()
    return add_account(db, "ana@example.com", 1, role="employee", employee_id=1)

def queue(db, account, kind="reset_password", **data):
    queue_mail(db, account, kind, **data)
    db.commit()
    return db.query(Mail).order_by(Mail.id.desc()).first()

def due_now(db):
    db.query(Mail).update({"next_attempt_at": utcnow()})
    db.commit()


def test_a_failure_is_tried_again_later(db, account, emails, monkeypatch, caplog):
    works = requests.post
    def fails(*args, **options):
        raise requests.ConnectTimeout("to ana@example.com token=abc")
    monkeypatch.setattr(requests, "post", fails)
    mail = queue(db, account)
    db.refresh(mail)
    assert (mail.status, mail.attempts) == ("pending", 1) and mail.next_attempt_at > utcnow()
    assert "ana@" not in caplog.text and "token" not in caplog.text and "ConnectTimeout" in caplog.text
    worker.deliver_pending()  # not yet
    db.refresh(mail)
    assert mail.attempts == 1

    monkeypatch.setattr(requests, "post", works)
    due_now(db)
    worker.deliver_pending()
    db.refresh(mail)
    assert (mail.status, len(emails)) == ("sent", 1)


def test_it_is_not_tried_for_ever(db, account, emails, monkeypatch):
    monkeypatch.setattr(providers, "_maileroo", lambda *args: (_ for _ in ()).throw(providers.MailError("no")))
    mail = queue(db, account, "change_email", new_email="new@example.com")
    for _ in range(10):
        due_now(db)
        worker.deliver_pending()
    db.refresh(mail)
    assert (mail.status, mail.attempts, mail.data) == ("failed", len(worker.RETRIES) + 1, {})


@pytest.mark.parametrize("change, kind, sent", [
    ({}, "announcement", 1), ({"is_active": False}, "reset_password", 0), ({"is_verified": False}, "announcement", 0),
    ({"is_verified": False}, "invitation", 1), ({"email_notifications": False}, "announcement", 0), ({"email_notifications": False}, "reset_password", 1),
])
def test_what_is_worth_sending(db, account, emails, change, kind, sent):
    for key, value in change.items():
        setattr(account, key, value)
    queue(db, account, kind, **({"title": "x"} if kind == "announcement" else {}))
    assert len(emails) == sent


def test_after_restoring_a_backup_old_emails_are_not_sent(db, account, emails):
    db.add(Mail(kind="reset_password", data={}, account_id=account.id, created_at=utcnow() - timedelta(hours=25), next_attempt_at=utcnow() - timedelta(hours=25)))
    db.commit()
    worker.deliver_pending()
    assert emails == [] and db.query(Mail).one().status == "dropped"


def test_if_the_change_is_undone_nothing_is_sent(db, account, emails):
    queue_mail(db, account, "announcement", title="x")
    db.rollback()
    db.commit()
    assert emails == [] and db.query(Mail).count() == 0


def test_every_text_in_every_language(db, account):
    data = {"title": "T <b>", "week_start": "2027-01-04", "dates": ["2027-01-05"], "first": "2027-01-05", "last": "2027-01-06", "new_email": "b@example.com"}
    account.company.name = "Bar <script> http://evil.example www.evil.example"
    for kind in TEXTS:
        for language in ("es", "en", "de"):
            account.language = language
            subject, plain, html = render(kind, account, data)
            assert "{" not in subject + plain + html and "\n" not in subject
            assert "<script>" not in html and "http://evil" not in plain and "www.evil" not in plain
            assert settings.public_base_url in plain or kind == "email_changed"
        assert set(TEXTS[kind]) == {"es", "en", "de"}


def test_cleaning(db, account, emails):
    old = utcnow() - timedelta(days=800)
    db.add_all([
        Mail(kind="x", data={}, account_id=1, status="sent", created_at=old), Notification(kind="x", data={}, account_id=1, created_at=old),
        AuditEntry(action="x", data={}, actor="owner", company_id=1, created_at=old), AuditEntry(action="x", data={}, actor="owner", company_id=1),
        Lock(employee_id=1, locked_date=date.today() - timedelta(days=400)), Lock(employee_id=1, locked_date=date.today() - timedelta(days=300)),
    ])
    db.commit()
    worker.clean()
    assert (db.query(Mail).count(), db.query(Notification).count(), db.query(AuditEntry).count(), db.query(Lock).count()) == (0, 0, 1, 2)
    db.get(Company, 1).retention_months = 12
    db.commit()
    worker.clean()
    assert db.query(Lock).count() == 1


def test_sign_ups_that_were_never_verified_do_not_keep_the_address(browser, db, emails):
    signup = {"company_name": "Bar", "email": "ana@example.com", "password": PASSWORD}
    browser.post("/auth/signup", json=signup)
    worker.clean()
    assert db.query(Company).count() == 1
    db.query(Account).update({"created_at": utcnow() - timedelta(hours=49)})
    db.commit()
    worker.clean()
    assert db.query(Company).count() == 0
    assert browser.post("/auth/signup", json=signup).status_code == 201


def test_companies_in_use_are_never_abandoned(db, account, emails):
    """One made before there was a mail provider, whose owner never needed to verify anything."""
    add_account(db, "owner@example.com", 1, is_verified=False, created_at=utcnow() - timedelta(days=30))
    account.is_verified = False
    db.commit()
    worker.clean()
    assert db.query(Company).count() == 1


class Mailbox(socketserver.StreamRequestHandler):
    """The least of SMTP that smtplib needs."""
    received = []

    def handle(self):
        self.wfile.write(b"220 test\r\n")
        while line := self.rfile.readline():
            command = line.strip().upper()
            if command == b"DATA":
                self.wfile.write(b"354 go\r\n")
                text = b""
                while (line := self.rfile.readline()) != b".\r\n":
                    text += line
                self.received.append(text.decode())
            if command == b"QUIT":
                self.wfile.write(b"221 bye\r\n")
                return
            self.wfile.write(b"250 ok\r\n")

def test_smtp(monkeypatch):
    with socketserver.ThreadingTCPServer(("127.0.0.1", 0), Mailbox) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        for name, value in {"mail_provider": "smtp", "smtp_host": "127.0.0.1", "smtp_port": server.server_address[1], "smtp_security": "none", "sender_email": "Turnos <no-reply@example.com>"}.items():
            monkeypatch.setattr(settings, name, value)
        assert settings.mail_enabled
        providers.send("ana@example.com", "Cambió tu turno", "Hola:\n\nTexto", "<p>Hola:</p>")
        server.shutdown()
    [text] = Mailbox.received
    assert "To: ana@example.com" in text and "multipart/alternative" in text and "@example.com>" in text
    monkeypatch.setattr(settings, "smtp_port", 1)
    with pytest.raises(providers.MailError):
        providers.send("ana@example.com", "x", "x", "x")


def test_alerts_are_not_repeated(monkeypatch, emails):
    monkeypatch.setattr(settings, "ops_email", "ops@example.com")
    monkeypatch.setattr(alerts, "Thread", lambda target, args, daemon: type("Now", (), {"start": lambda self: target(*args)})())
    alerts._last.clear()
    for _ in range(3):
        alerts.alert("error in GET /x", "text")
    alerts.alert("another", "text")
    assert [email["data"]["subject"] for email in emails] == ["GastroScheduler: error in GET /x", "GastroScheduler: another"]


def test_health(browser, db, account, monkeypatch):
    assert browser.get("/health").json() == {"status": "ok"}
    db.add(Mail(kind="x", data={}, account_id=1, attempts=3, created_at=utcnow() - timedelta(hours=2)))
    db.commit()
    assert browser.get("/health").json() == {"status": "degraded"}


def test_the_thread(db, account, emails, monkeypatch):
    """Really in the background: it wakes up, survives an error and stops."""
    calls = []
    def deliver():
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("the database is restarting")
    monkeypatch.setattr(worker, "deliver_pending", deliver)
    monkeypatch.setattr(worker, "EVERY", 0.05)
    thread = worker.start()
    for _ in range(100):
        if len(calls) >= 3:
            break
        thread.join(0.05)
    worker.stop(thread)
    assert len(calls) >= 3 and not thread.is_alive()
