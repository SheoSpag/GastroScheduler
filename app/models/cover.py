from sqlalchemy import Boolean, CheckConstraint, Column, Date, DateTime, ForeignKey, Index, Integer, String, UniqueConstraint, false, text
from sqlalchemy.orm import relationship

from app.db.db import Base
from app.utils.clock import utcnow

OPEN, FILLED, CANCELLED = "open", "filled", "cancelled"
YES, NO = "yes", "no"


class CoverRequest(Base):
    """
    Somebody does not come, and the others are asked whether they can. What is needed to read it is copied from the
    shift. Those who are asked see the shift, and never who is missing nor why: being ill is nobody else's business.
    """
    __tablename__ = "cover_request"

    id = Column(Integer, primary_key=True)
    status = Column(String, nullable=False, default=OPEN, server_default=OPEN)
    date = Column(Date, nullable=False)
    start_date_time = Column(DateTime, nullable=False)
    end_date_time = Column(DateTime, nullable=False)
    area_name = Column(String, nullable=False)
    role_name = Column(String, nullable=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)  # UTC
    closed_at = Column(DateTime, nullable=True)  # UTC

    shift_id = Column(Integer, ForeignKey("shift.id", ondelete="SET NULL"), nullable=True, index=True)
    shift = relationship("Shift")
    branch_id = Column(Integer, ForeignKey("branch.id", ondelete="CASCADE"), nullable=False)
    branch = relationship("Branch")
    created_by_id = Column(Integer, ForeignKey("account.id", ondelete="SET NULL"), nullable=True, index=True)
    absent_id = Column(Integer, ForeignKey("employee.id", ondelete="SET NULL"), nullable=True, index=True)
    absent = relationship("Employee", foreign_keys=[absent_id])
    covered_by_id = Column(Integer, ForeignKey("employee.id", ondelete="SET NULL"), nullable=True, index=True)
    covered_by = relationship("Employee", foreign_keys=[covered_by_id])

    answers = relationship("CoverAnswer", back_populates="request", cascade="all, delete-orphan", passive_deletes=True, order_by="CoverAnswer.id")

    __table_args__ = (
        CheckConstraint("status IN ('open', 'filled', 'cancelled')", name="ck_cover_request_status"),
        Index("ix_cover_request_branch_id_date", "branch_id", "date"),
        Index("ix_cover_request_open", "shift_id", unique=True, postgresql_where=text("status = 'open'"), sqlite_where=text("status = 'open'")),
    )


class CoverAnswer(Base):
    """Somebody who was asked, and what they said if they did."""
    __tablename__ = "cover_answer"

    id = Column(Integer, primary_key=True)
    answer = Column(String, nullable=True)
    answered_at = Column(DateTime, nullable=True)  # UTC
    is_told = Column(Boolean, nullable=False, default=False, server_default=false())  # whoever asked was already told that they can

    request_id = Column(Integer, ForeignKey("cover_request.id", ondelete="CASCADE"), nullable=False)
    request = relationship("CoverRequest", back_populates="answers")
    employee_id = Column(Integer, ForeignKey("employee.id", ondelete="CASCADE"), nullable=False, index=True)
    employee = relationship("Employee")

    __table_args__ = (
        UniqueConstraint("request_id", "employee_id", name="cover_answer_request_id_employee_id_key"),
        CheckConstraint("answer IN ('yes', 'no')", name="ck_cover_answer_answer"),
    )
