from sqlalchemy import Column, Integer, String, ForeignKey, UniqueConstraint
from sqlalchemy.orm import relationship
from app.db.db import Base

class Branch(Base):
    """Deleting it deletes everything inside, managers included. The database does it (ON DELETE CASCADE)."""
    __tablename__ = "branch"
    
    id = Column(Integer, primary_key=True)
    address = Column(String, nullable=False)
    
    company_id = Column(Integer, ForeignKey('company.id', ondelete="CASCADE"), nullable=False, index=True)
    company = relationship("Company", back_populates="branches")
    
    employees = relationship("Employee", back_populates="branch", cascade="all, delete-orphan", passive_deletes=True)
    
    days_settings = relationship("DaySettings", back_populates="branch", cascade="all, delete-orphan", passive_deletes=True)
    
    areas = relationship("Area", back_populates="branch", cascade="all, delete-orphan", passive_deletes=True, order_by="Area.id")

    # The managers' foreign key needs it.
    __table_args__ = (UniqueConstraint("id", "company_id", name="branch_id_company_id_key"),)
