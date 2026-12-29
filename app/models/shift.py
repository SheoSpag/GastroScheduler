from sqlalchemy import Boolean, Column, Integer, DateTime, Date, ForeignKey, Index, false
from sqlalchemy.orm import relationship
from app.db.db import Base

class Shift(Base):
    """The working copy of the schedule. Employees never see it, only what is published (see publication.py)."""
    __tablename__ = "shift"
    
    id = Column(Integer, primary_key=True)
    start_date_time = Column(DateTime, nullable=False)
    end_date_time = Column(DateTime, nullable=False)
    date = Column(Date, nullable=False, index=True)
    is_pinned = Column(Boolean, nullable=False, default=False, server_default=false())  # the planner leaves it where it is
    version = Column(Integer, nullable=False, default=1, server_default="1")  # how many times it was saved
    
    role_id = Column(Integer, ForeignKey("role.id", ondelete="CASCADE"), nullable=False, index=True)
    role = relationship("Role") # USAR JOINEDLOAD PARA CONSULTAS CON SESSION.QUERY
    
    employee_id = Column(Integer, ForeignKey("employee.id", ondelete="CASCADE"), nullable=False)
    employee = relationship("Employee", back_populates="shifts")
    
    __table_args__ = (Index("ix_shift_employee_id_date", "employee_id", "date"),)