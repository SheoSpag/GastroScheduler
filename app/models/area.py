from sqlalchemy import CheckConstraint, Column, Integer, Time, String, ForeignKey
from sqlalchemy.orm import relationship
from app.db.db import Base

class Area(Base):
    __tablename__ = "area"
    
    id = Column(Integer, primary_key=True)
    opening_time = Column(Time, nullable=False)
    closing_time = Column(Time, nullable=False)
    minimum_staff = Column(Integer, default=1)
    maximum_staff = Column(Integer, nullable=False)
    name = Column(String, nullable=False)
    # Without one, the interface takes it from the name.
    emoji = Column(String)
    
    branch_id = Column(Integer, ForeignKey("branch.id", ondelete="CASCADE"), nullable=False, index=True)
    branch = relationship("Branch", back_populates="areas")

    
    roles = relationship("Role", back_populates="area", cascade="all, delete-orphan", passive_deletes=True)

    peaks = relationship("AreaPeak", cascade="all, delete-orphan", passive_deletes=True, order_by="AreaPeak.id", lazy="selectin")


class AreaPeak(Base):
    """A part of a week day in which the area needs another minimum, larger or smaller. It may end after midnight."""
    __tablename__ = "area_peak"

    id = Column(Integer, primary_key=True)
    week_day = Column(Integer, nullable=False)
    start_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=False)
    minimum_staff = Column(Integer, nullable=False)

    area_id = Column(Integer, ForeignKey("area.id", ondelete="CASCADE"), nullable=False, index=True)

    __table_args__ = (CheckConstraint("week_day BETWEEN 0 AND 6 AND minimum_staff >= 0", name="area_peak_check"),)
