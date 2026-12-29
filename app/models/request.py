from sqlalchemy import CheckConstraint, Column, Date, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship
from app.db.db import Base
from app.utils.clock import utcnow

PENDING, APPROVED, REJECTED, CANCELLED = "pending", "approved", "rejected", "cancelled"


class TimeOffRequest(Base):
    """Days an employee asks for. Approving it blocks them (Lock). Being sick is not a request: whoever plans records it."""
    __tablename__ = "time_off_request"

    id = Column(Integer, primary_key=True)
    kind = Column(String, nullable=False)
    first_date = Column(Date, nullable=False)
    last_date = Column(Date, nullable=False)
    note = Column(String, nullable=True)
    status = Column(String, nullable=False, default=PENDING, server_default=PENDING)
    answer = Column(String, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)  # UTC
    decided_at = Column(DateTime, nullable=True)  # UTC

    decided_by_id = Column(Integer, ForeignKey("account.id", ondelete="SET NULL"), nullable=True, index=True)

    employee_id = Column(Integer, ForeignKey("employee.id", ondelete="CASCADE"), nullable=False, index=True)
    employee = relationship("Employee")

    __table_args__ = (
        CheckConstraint("kind IN ('vacation', 'unavailable')", name="time_off_request_kind_check"),
        CheckConstraint("status IN ('pending', 'approved', 'rejected', 'cancelled')", name="time_off_request_status_check"),
        CheckConstraint("first_date <= last_date", name="time_off_request_dates_check"),
    )
