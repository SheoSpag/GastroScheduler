from sqlalchemy import Boolean, CheckConstraint, Column, Date, Integer, String, false, true
from sqlalchemy.orm import relationship
from app.db.db import Base
from app.utils.shift_rules import SchedulingRules

# "none" is a company without a subscription to control: nothing is limited.
SUBSCRIPTIONS = ("none", "trial", "active", "past_due", "canceled")


class Company(Base):
    """
    The rules are those the planner and the manual shifts must meet. The ranges are repeated in the database
    because a longer shift or a shorter rest has legal conditions that the application does not follow up.
    """
    __tablename__ = 'company'
    
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)

    time_zone = Column(String, nullable=False, default="Europe/Berlin", server_default="Europe/Berlin")
    currency = Column(String, nullable=False, default="EUR", server_default="EUR")

    min_shift_minutes = Column(Integer, nullable=False, default=240, server_default="240")
    max_shift_minutes = Column(Integer, nullable=False, default=480, server_default="480")
    min_rest_minutes = Column(Integer, nullable=False, default=660, server_default="660")
    max_days_per_week = Column(Integer, nullable=False, default=6, server_default="6")
    max_week_minutes = Column(Integer, nullable=False, default=2880, server_default="2880")
    notice_days = Column(Integer, nullable=False, default=4, server_default="4")
    breaks_paid = Column(Boolean, nullable=False, default=True, server_default=true())
    retention_months = Column(Integer, nullable=True)  # None keeps everything

    is_suspended = Column(Boolean, nullable=False, default=False, server_default=false())
    subscription = Column(String, nullable=False, default="none", server_default="none")
    paid_until = Column(Date, nullable=True)
    
    branches = relationship("Branch", back_populates="company", cascade="all, delete-orphan", passive_deletes=True)

    __table_args__ = (
        CheckConstraint("min_shift_minutes BETWEEN 60 AND max_shift_minutes AND max_shift_minutes <= 600", name="company_shift_check"),
        CheckConstraint("min_rest_minutes BETWEEN 660 AND 1440", name="company_rest_check"),
        CheckConstraint("max_days_per_week BETWEEN 1 AND 6 AND max_week_minutes BETWEEN 60 AND 3600", name="company_week_check"),
        CheckConstraint("notice_days BETWEEN 0 AND 28 AND (retention_months IS NULL OR retention_months BETWEEN 6 AND 120)", name="company_days_check"),
        CheckConstraint("subscription IN ('none', 'trial', 'active', 'past_due', 'canceled')", name="company_subscription_check"),
    )

    @property
    def rules(self) -> SchedulingRules:
        return SchedulingRules(
            min_shift_minutes=self.min_shift_minutes, max_shift_minutes=self.max_shift_minutes,
            min_rest_minutes=self.min_rest_minutes, max_days_per_week=self.max_days_per_week, max_week_minutes=self.max_week_minutes,
            breaks_paid=self.breaks_paid,
        )
