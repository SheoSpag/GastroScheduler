from sqlalchemy import Boolean, Integer, String, Float, Column, ForeignKey, false, true
from sqlalchemy.orm import relationship
from app.db.db import Base

from app.models.employee_role import employee_role


class Employee(Base):
    __tablename__ = "employee"
    
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    hourly_wage = Column(Float, nullable=True)
    monthly_hours = Column(Integer, nullable=False)
    is_active = Column(Boolean, nullable=False, default=True, server_default=true())  # False: they left, but their history stays
    is_minor = Column(Boolean, nullable=False, default=False, server_default=false())
    
    branch_id = Column(Integer, ForeignKey("branch.id", ondelete="CASCADE"), nullable=False, index=True)
    branch = relationship("Branch", back_populates="employees")
    
    locks = relationship("Lock", back_populates="employee", cascade="all, delete-orphan", passive_deletes=True)
    
    shifts = relationship("Shift", back_populates="employee", cascade="all, delete-orphan", passive_deletes=True)
    
    roles = relationship("Role", secondary=employee_role, back_populates="employees", passive_deletes=True, order_by="Role.id")

    account = relationship("Account", back_populates="employee", uselist=False, passive_deletes=True)

    @property
    def access(self):
        """Whether they can use the portal: none, invited (they have not chosen a password yet), active or disabled."""
        if not self.account:
            return "none"
        if not self.account.is_active:
            return "disabled"
        return "invited" if self.account.must_change_password else "active"

    @property
    def mail_failed(self) -> bool:
        return bool(self.account and self.account.mail_failed)

    @property
    def login(self):
        return self.account.email if self.account else None

    @property
    def role_ids(self):
        return [role.id for role in self.roles]