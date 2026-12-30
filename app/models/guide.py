from sqlalchemy import JSON, BigInteger, CheckConstraint, Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship
from app.db.db import Base
from app.utils.clock import utcnow


class SetupGuide(Base):
    """
    What the owner has answered about a branch and has not confirmed yet. It configures nothing: that is done by
    app/crud/guide.py when it is confirmed. `messages` is the chat, kept only until it ends or is left for some days.
    """
    __tablename__ = "setup_guide"

    branch_id = Column(Integer, ForeignKey("branch.id", ondelete="CASCADE"), primary_key=True, autoincrement=False)
    branch = relationship("Branch")
    status = Column(String, nullable=False, default="open", server_default="open")
    step = Column(String, nullable=True)
    draft = Column(JSON, nullable=False, default=dict)
    messages = Column(JSON, nullable=False, default=list)
    message_count = Column(Integer, nullable=False, default=0, server_default="0")  # of the user; it stays when the chat is deleted
    version = Column(Integer, nullable=False, default=0, server_default="0")
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)  # UTC

    __table_args__ = (CheckConstraint("status IN ('open', 'skipped', 'done')", name="ck_setup_guide_status"),)
    __mapper_args__ = {"version_id_col": version}


class AssistantUsage(Base):
    """What each answer of the assistant cost, to keep its limits. Without what was said. It outlives the company, for the general limit."""
    __tablename__ = "assistant_usage"

    id = Column(Integer, primary_key=True)
    company_id = Column(Integer, ForeignKey("company.id", ondelete="SET NULL"), nullable=True, index=True)
    model = Column(String, nullable=False)
    input_tokens = Column(Integer, nullable=False, default=0, server_default="0")
    output_tokens = Column(Integer, nullable=False, default=0, server_default="0")
    cost = Column(BigInteger, nullable=False)  # millionths of a dollar
    created_at = Column(DateTime, nullable=False, default=utcnow, index=True)  # UTC
