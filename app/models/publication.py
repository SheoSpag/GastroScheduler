from sqlalchemy import JSON, Column, Date, DateTime, ForeignKey, Index, Integer, String, Boolean, UniqueConstraint, text, true
from sqlalchemy.orm import relationship
from app.db.db import Base
from app.utils.clock import utcnow


class ScheduleVersion(Base):
    """A week of a branch as it was published. It is never changed: publishing again makes another one."""
    __tablename__ = "schedule_version"

    id = Column(Integer, primary_key=True)
    week_start = Column(Date, nullable=False)
    number = Column(Integer, nullable=False)
    is_current = Column(Boolean, nullable=False, default=True, server_default=true())
    published_at = Column(DateTime, nullable=False, default=utcnow)  # UTC
    changes = Column(JSON, nullable=False)  # how many shifts were added, changed and removed

    published_by_id = Column(Integer, ForeignKey("account.id", ondelete="SET NULL"), nullable=True, index=True)
    published_by = relationship("Account")

    branch_id = Column(Integer, ForeignKey("branch.id", ondelete="CASCADE"), nullable=False)
    branch = relationship("Branch")

    shifts = relationship("PublishedShift", back_populates="version", cascade="all, delete-orphan", passive_deletes=True, order_by="PublishedShift.start_date_time")

    __table_args__ = (
        UniqueConstraint("branch_id", "week_start", "number", name="schedule_version_number_key"),
        Index(
            "ix_schedule_version_current", "branch_id", "week_start", unique=True,
            postgresql_where=text("is_current"), sqlite_where=text("is_current"),
        ),
    )


class PublishedShift(Base):
    """
    What it needs to be read is copied, so that deleting an area or a job later does not change the history.
    Deleting an employee does remove who they were.
    """
    __tablename__ = "published_shift"

    id = Column(Integer, primary_key=True)
    start_date_time = Column(DateTime, nullable=False)
    end_date_time = Column(DateTime, nullable=False)
    date = Column(Date, nullable=False)
    break_minutes = Column(Integer, nullable=False)
    area_name = Column(String, nullable=False)
    role_name = Column(String, nullable=False)
    role_id = Column(Integer, nullable=False)  # only to restore it: the job may not exist any more

    employee_id = Column(Integer, ForeignKey("employee.id", ondelete="SET NULL"), nullable=True)
    employee = relationship("Employee")

    version_id = Column(Integer, ForeignKey("schedule_version.id", ondelete="CASCADE"), nullable=False, index=True)
    version = relationship("ScheduleVersion", back_populates="shifts")

    __table_args__ = (Index("ix_published_shift_employee_id_date", "employee_id", "date"),)
