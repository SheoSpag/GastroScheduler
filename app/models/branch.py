from sqlalchemy import JSON, Boolean, CheckConstraint, Column, Float, Integer, String, ForeignKey, UniqueConstraint, false
from sqlalchemy.orm import relationship
from app.db.db import Base

class Branch(Base):
    """Deleting it deletes everything inside, managers included. The database does it (ON DELETE CASCADE)."""
    __tablename__ = "branch"
    
    id = Column(Integer, primary_key=True)
    address = Column(String, nullable=False)

    # The time clock: see app/crud/clock.py. Whoever arrives must be on one of these networks, or this near.
    clock_enabled = Column(Boolean, nullable=False, default=False, server_default=false())
    latitude = Column(Float)
    longitude = Column(Float)
    clock_radius = Column(Integer, nullable=False, default=50, server_default="50")  # metres
    clock_networks = Column(JSON(none_as_null=True))
    
    company_id = Column(Integer, ForeignKey('company.id', ondelete="CASCADE"), nullable=False, index=True)
    company = relationship("Company", back_populates="branches")
    
    employees = relationship("Employee", back_populates="branch", cascade="all, delete-orphan", passive_deletes=True)
    
    days_settings = relationship("DaySettings", back_populates="branch", cascade="all, delete-orphan", passive_deletes=True)
    
    areas = relationship("Area", back_populates="branch", cascade="all, delete-orphan", passive_deletes=True, order_by="Area.id")

    # The managers' foreign key needs it.
    __table_args__ = (
        UniqueConstraint("id", "company_id", name="branch_id_company_id_key"),
        CheckConstraint("clock_radius BETWEEN 25 AND 1000 AND (latitude IS NULL) = (longitude IS NULL)", name="ck_branch_clock"),
    )
