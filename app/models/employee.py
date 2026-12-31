from sqlalchemy import JSON, Boolean, CheckConstraint, Column, Date, Float, ForeignKey, Integer, String, Time, false, true
from sqlalchemy.orm import object_session, relationship
from app.db.db import Base

from app.models.clock import TimeEntry
from app.models.employee_role import employee_role


class Employee(Base):
    __tablename__ = "employee"
    
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    pay_type = Column(String, nullable=False, default="hourly", server_default="hourly")  # hourly or salary
    hourly_wage = Column(Float, nullable=True)
    monthly_salary = Column(Float, nullable=True)  # gross
    monthly_hours = Column(Integer, nullable=False)
    is_active = Column(Boolean, nullable=False, default=True, server_default=true())  # False: they left, but their history stays
    is_minor = Column(Boolean, nullable=False, default=False, server_default=false())
    
    # What they would rather do. It gives way whenever somebody is needed, and never adds hours.
    preferred_role_id = Column(Integer, ForeignKey("role.id", ondelete="SET NULL"), index=True)
    preferred_days = Column(JSON(none_as_null=True))
    preferred_band = Column(String)  # morning, evening or nothing
    # Only for who has a role of management: preferred (another one if there is no other way), only (never another one) or any.
    management_mode = Column(String, nullable=False, default="preferred", server_default="preferred")

    branch_id = Column(Integer, ForeignKey("branch.id", ondelete="CASCADE"), nullable=False, index=True)
    branch = relationship("Branch", back_populates="employees")
    
    locks = relationship("Lock", back_populates="employee", cascade="all, delete-orphan", passive_deletes=True)
    
    shifts = relationship("Shift", back_populates="employee", cascade="all, delete-orphan", passive_deletes=True)
    
    roles = relationship("Role", secondary=employee_role, back_populates="employees", passive_deletes=True, order_by="Role.id")

    bonuses = relationship("EmployeeBonus", cascade="all, delete-orphan", passive_deletes=True, order_by="EmployeeBonus.id")

    account = relationship("Account", back_populates="employee", uselist=False, passive_deletes=True)

    __table_args__ = (
        CheckConstraint("pay_type IN ('hourly', 'salary')", name="ck_employee_pay_type"),
        CheckConstraint("preferred_band IN ('morning', 'evening')", name="ck_employee_preferred_band"),
        CheckConstraint("management_mode IN ('preferred', 'only', 'any')", name="ck_employee_management_mode"),
    )

    @property
    def access(self):
        """Whether they can use the portal: none, invited (they have not chosen a password yet), active or disabled."""
        if not self.account:
            return "none"
        if not self.account.is_active:
            return "disabled"
        return "invited" if self.account.must_change_password else "active"

    @property
    def is_working(self) -> bool:
        """They have started and have not left yet."""
        return object_session(self).query(TimeEntry.id).filter(TimeEntry.employee_id == self.id, TimeEntry.is_running).first() is not None

    @property
    def mail_failed(self) -> bool:
        return bool(self.account and self.account.mail_failed)

    @property
    def login(self):
        return self.account.email if self.account else None

    @property
    def role_ids(self):
        return [role.id for role in self.roles]

    @property
    def leads(self) -> bool:
        """Whether they are of management and that is what they should do. It has nothing to do with the managers who use the application."""
        return self.management_mode != "any" and any(role.is_management for role in self.roles)


class EmployeeBonus(Base):
    """What they earn on top of their pay on some days. The interface works out the cost: see web/assets/js/pay.js."""
    __tablename__ = "employee_bonus"

    id = Column(Integer, primary_key=True)
    kind = Column(String, nullable=False)  # per_hour, percent (of the base of the hour) or per_shift
    amount = Column(Float, nullable=False)
    # One of the two: the days of every week, or a single date
    week_days = Column(JSON(none_as_null=True))
    on_date = Column(Date)
    # Only a part of those days, or all of them without it. It may end after midnight.
    start_time = Column(Time)
    end_time = Column(Time)

    employee_id = Column(Integer, ForeignKey("employee.id", ondelete="CASCADE"), nullable=False, index=True)

    __table_args__ = (CheckConstraint("kind IN ('per_hour', 'percent', 'per_shift')", name="ck_employee_bonus_kind"),)
