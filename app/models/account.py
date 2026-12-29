from sqlalchemy import Boolean, CheckConstraint, Column, ForeignKey, ForeignKeyConstraint, Integer, String, false, true
from sqlalchemy.orm import relationship
from app.db.db import Base

OWNER = "owner"
MANAGER = "manager"


class Account(Base):
    """
    Someone who can log in. An owner sees their whole company and a manager only one branch of it.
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

    __table_args__ = (
        CheckConstraint(
            "(role = 'owner' AND branch_id IS NULL) OR (role = 'manager' AND branch_id IS NOT NULL)",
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
