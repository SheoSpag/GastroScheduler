from sqlalchemy import Boolean, Column, Integer, String, ForeignKey, false
from sqlalchemy.orm import relationship
from app.db.db import Base

from app.models.employee_role import employee_role


class Role(Base):
    __tablename__ = "role"
    
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=True)
    # All the roles of an area are of management or none is: its minimum gives way, those of the others never do.
    is_management = Column(Boolean, nullable=False, default=False, server_default=false())
    
    area_id = Column(Integer, ForeignKey("area.id", ondelete="CASCADE"), nullable=False, index=True)
    area = relationship("Area", back_populates="roles")
    
    employees = relationship("Employee", secondary=employee_role, back_populates="roles", passive_deletes=True)