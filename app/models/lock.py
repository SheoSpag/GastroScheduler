from sqlalchemy import Column, Integer, Date, DateTime, String, ForeignKey, UniqueConstraint, Enum as SQLEnum
from sqlalchemy.orm import relationship
from app.db.db import Base
from app.utils.clock import utcnow

from app.models.lock_reason import LockReason


class Lock(Base):
    __tablename__ = "lock"
    id = Column(Integer, primary_key=True)
    locked_date = Column(Date, nullable=False)
    note = Column(String, nullable=True)
    lock_reason = Column(SQLEnum(LockReason), default=LockReason.WISH)
    created_at = Column(DateTime, default=utcnow)  # UTC
    missed_minutes = Column(Integer, nullable=True)  # that they were going to work, without the break
    reason_before = Column(SQLEnum(LockReason), nullable=True)  # why they were away before it was noted that they do not come
    
    employee_id = Column(Integer, ForeignKey("employee.id", ondelete="CASCADE"), nullable=False)    
    employee = relationship("Employee", back_populates="locks")

    # The approved request it comes from, if any.
    request_id = Column(Integer, ForeignKey("time_off_request.id", ondelete="CASCADE"), nullable=True, index=True)
    
    
    __table_args__ = (
        UniqueConstraint("employee_id", "locked_date"),
    )