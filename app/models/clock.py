from sqlalchemy import Boolean, CheckConstraint, Column, Date, DateTime, ForeignKey, Index, Integer, String, text, true
from sqlalchemy.orm import relationship

from app.db.db import Base

# How it is known that somebody was at work. Where they were is never kept, only which of these it was.
LOCATION, NETWORK, NOTHING, BY_MANAGER = "location", "network", "nothing", "manager"
FINE, PENDING, REJECTED = "fine", "pending", "rejected"


class TimeEntry(Base):
    """
    When somebody really worked, as they marked it or as a manager corrected it. The plan is another thing (Shift):
    what was planned is copied here, because it can change later. Without an end and not running, they forgot to leave.
    """
    __tablename__ = "time_entry"

    id = Column(Integer, primary_key=True)
    date = Column(Date, nullable=False)  # of the shift, or the day they arrived
    started_at = Column(DateTime, nullable=False)  # UTC
    ended_at = Column(DateTime, nullable=True)  # UTC
    is_running = Column(Boolean, nullable=False, default=True, server_default=true())
    start_proof = Column(String, nullable=False)
    end_proof = Column(String, nullable=True)
    planned_start = Column(DateTime, nullable=True)  # local, like the shifts
    planned_end = Column(DateTime, nullable=True)
    review = Column(String, nullable=False, default=FINE, server_default=FINE)  # pending: a manager has to look at it. rejected: it does not count
    approved_at = Column(DateTime, nullable=True)  # UTC
    note = Column(String, nullable=True)  # of a manager
    version = Column(Integer, nullable=False, default=1, server_default="1")

    approved_by_id = Column(Integer, ForeignKey("account.id", ondelete="SET NULL"), nullable=True, index=True)

    employee_id = Column(Integer, ForeignKey("employee.id", ondelete="CASCADE"), nullable=False)
    employee = relationship("Employee")

    branch_id = Column(Integer, ForeignKey("branch.id", ondelete="CASCADE"), nullable=False)
    branch = relationship("Branch")

    breaks = relationship("TimeBreak", cascade="all, delete-orphan", passive_deletes=True, order_by="TimeBreak.started_at")

    __table_args__ = (
        CheckConstraint("review IN ('fine', 'pending', 'rejected')", name="ck_time_entry_review"),
        CheckConstraint("ended_at IS NULL OR ended_at >= started_at", name="ck_time_entry_end"),
        CheckConstraint("NOT is_running OR ended_at IS NULL", name="ck_time_entry_running"),
        Index("ix_time_entry_employee_id_date", "employee_id", "date"),
        Index("ix_time_entry_branch_id_date", "branch_id", "date"),
        Index("ix_time_entry_running", "employee_id", unique=True, postgresql_where=text("is_running"), sqlite_where=text("is_running")),
    )


class TimeBreak(Base):
    __tablename__ = "time_break"

    id = Column(Integer, primary_key=True)
    started_at = Column(DateTime, nullable=False)  # UTC
    ended_at = Column(DateTime, nullable=True)  # UTC; without it, they are on it

    entry_id = Column(Integer, ForeignKey("time_entry.id", ondelete="CASCADE"), nullable=False, index=True)

    __table_args__ = (CheckConstraint("ended_at IS NULL OR ended_at >= started_at", name="ck_time_break_end"),)
