from sqlalchemy import JSON, Column, Date, DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.orm import relationship
from app.db.db import Base
from app.utils.clock import utcnow


class Announcement(Base):
    """A notice for everyone who works in a branch."""
    __tablename__ = "announcement"

    id = Column(Integer, primary_key=True)
    title = Column(String, nullable=False)
    body = Column(String, nullable=False)
    expires_on = Column(Date, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)  # UTC

    branch_id = Column(Integer, ForeignKey("branch.id", ondelete="CASCADE"), nullable=False, index=True)
    branch = relationship("Branch")


class Notification(Base):
    """Something an account is told inside the application. `data` never has anything others should not know."""
    __tablename__ = "notification"

    id = Column(Integer, primary_key=True)
    kind = Column(String, nullable=False)
    data = Column(JSON, nullable=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)  # UTC
    read_at = Column(DateTime, nullable=True)  # UTC

    account_id = Column(Integer, ForeignKey("account.id", ondelete="CASCADE"), nullable=False, index=True)


class Mail(Base):
    """
    An email to send. It is saved together with the change that causes it and sent by app/worker.py.
    It has what the text is made from, never the text or its links: those are made when it is sent, so
    that a copy of the database has no key to any account.
    """
    __tablename__ = "mail"

    id = Column(Integer, primary_key=True)
    kind = Column(String, nullable=False)
    data = Column(JSON, nullable=False)
    to_email = Column(String, nullable=True)  # None: the address of the account
    status = Column(String, nullable=False, default="pending", server_default="pending")  # pending, sent, failed or dropped
    attempts = Column(Integer, nullable=False, default=0, server_default="0")
    next_attempt_at = Column(DateTime, nullable=False, default=utcnow)  # UTC
    created_at = Column(DateTime, nullable=False, default=utcnow)  # UTC

    account_id = Column(Integer, ForeignKey("account.id", ondelete="CASCADE"), nullable=False, index=True)
    account = relationship("Account")

    __table_args__ = (Index("ix_mail_status_next_attempt_at", "status", "next_attempt_at"),)
