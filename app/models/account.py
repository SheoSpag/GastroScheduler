from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, ForeignKey, ForeignKeyConstraint, Integer, String, false, true
from sqlalchemy.orm import relationship
from app.db.db import Base
from app.utils.clock import utcnow

OWNER = "owner"
MANAGER = "manager"
EMPLOYEE = "employee"


class Account(Base):
    """
    Someone who can log in. An owner sees their whole company and a manager only one branch of it.
    An employee only sees what is theirs, through /me: their branch is not here but in `employee`, so
    that a query made for managers finds nothing for them.
    `email` is what they log in with. Employees without an email have a user name instead, without an @.
    `token_version` is written in every session token: adding one to it ends all the sessions.
    """
    __tablename__ = "account"

    id = Column(Integer, primary_key=True)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    role = Column(String, nullable=False)
    is_verified = Column(Boolean, nullable=False, default=False, server_default=false())
    is_active = Column(Boolean, nullable=False, default=True, server_default=true())
    must_change_password = Column(Boolean, nullable=False, default=False, server_default=false())
    token_version = Column(Integer, nullable=False, default=0, server_default="0")

    company_id = Column(Integer, ForeignKey("company.id", ondelete="CASCADE"), nullable=False, index=True)
    company = relationship("Company")

    branch_id = Column(Integer, nullable=True, index=True)

    employee_id = Column(Integer, ForeignKey("employee.id", ondelete="CASCADE"), nullable=True, unique=True)
    employee = relationship("Employee", back_populates="account")

    language = Column(String, nullable=False, default="es", server_default="es")
    email_notifications = Column(Boolean, nullable=False, default=True, server_default=true())
    created_at = Column(DateTime, nullable=False, default=utcnow)  # UTC; of an employee, of the last invitation
    tour_pending = Column(Boolean, nullable=False, default=False, server_default=false())  # the short tour of the app has not been shown
    mail_failed = Column(Boolean, nullable=False, default=False, server_default=false())  # the last one could not be delivered

    @property
    def settings(self):
        return None if self.role == EMPLOYEE else self.company

    @property
    def time_zone(self) -> str:
        return self.company.time_zone

    @property
    def employee_name(self):
        return self.employee.name if self.employee else None

    @property
    def clock_enabled(self) -> bool:
        """Whether they mark when they start and finish. If it is turned off halfway, whoever is working can still leave."""
        return bool(self.employee and (self.employee.branch.clock_enabled or self.employee.is_working))

    @property
    def has_email(self) -> bool:
        return "@" in self.email

    __table_args__ = (
        CheckConstraint(
            "(role = 'owner' AND branch_id IS NULL AND employee_id IS NULL) OR (role = 'manager' AND branch_id IS NOT NULL AND employee_id IS NULL)"
            " OR (role = 'employee' AND branch_id IS NULL AND employee_id IS NOT NULL)",
            name="account_role_check",
        ),
        CheckConstraint("email = lower(email)", name="account_email_check"),
        # Both columns together, so a manager's branch can never be of another company.
        ForeignKeyConstraint(
            ["branch_id", "company_id"], ["branch.id", "branch.company_id"], ondelete="CASCADE", name="account_branch_id_fkey",
        ),
    )
    # The database returns the new token_version in the same UPDATE.
    __mapper_args__ = {"eager_defaults": True}
