from sqlalchemy import Column, Integer, DateTime, Date, ForeignKey, Index
from sqlalchemy.orm import relationship
from app.db.db import Base

class Shift(Base):
    __tablename__ = "shift"
    
    id = Column(Integer, primary_key=True)
    start_date_time = Column(DateTime, nullable=False)
    end_date_time = Column(DateTime, nullable=False)
    date = Column(Date, nullable=False, index=True)
    
    role_id = Column(Integer, ForeignKey("role.id", ondelete="CASCADE"), nullable=False, index=True)
    role = relationship("Role") # USAR JOINEDLOAD PARA CONSULTAS CON SESSION.QUERY
    
    employee_id = Column(Integer, ForeignKey("employee.id", ondelete="CASCADE"), nullable=False)
    employee = relationship("Employee", back_populates="shifts")
    
    __table_args__ = (Index("ix_shift_employee_id_date", "employee_id", "date"),)