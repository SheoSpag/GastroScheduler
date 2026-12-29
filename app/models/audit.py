from sqlalchemy import JSON, Column, DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.orm import relationship
from app.db.db import Base
from app.utils.clock import utcnow


class AuditEntry(Base):
    """
    Who did what. It has ids and names of fields, never wages, notes, reasons of an absence, passwords or links.
    """
    __tablename__ = "audit_entry"

    id = Column(Integer, primary_key=True)
    action = Column(String, nullable=False)
    entity_id = Column(Integer, nullable=True)
    data = Column(JSON, nullable=False)
    actor = Column(String, nullable=False)  # owner, manager, employee, support or system
    created_at = Column(DateTime, nullable=False, default=utcnow)  # UTC

    account_id = Column(Integer, ForeignKey("account.id", ondelete="SET NULL"), nullable=True, index=True)
    account = relationship("Account")

    company_id = Column(Integer, ForeignKey("company.id", ondelete="CASCADE"), nullable=False)

    __table_args__ = (Index("ix_audit_entry_company_id_id", "company_id", "id"),)
