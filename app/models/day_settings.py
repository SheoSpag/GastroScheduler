from sqlalchemy import Boolean, Column, Integer, ForeignKey, PrimaryKeyConstraint, Time, false
from sqlalchemy.orm import relationship
from app.db.db import Base

class DaySettings(Base):
    __tablename__ = "day_setting"

    week_day = Column(Integer, nullable=False)
    morning_intensity = Column(Integer, default=0)
    afternoon_intensity = Column(Integer, default=0)
    evening_intensity = Column(Integer, default=0)
    opening = Column(Time, nullable=False)
    closing = Column(Time, nullable=False)
    is_closed = Column(Boolean, nullable=False, default=False, server_default=false())
    
    branch_id = Column(Integer, ForeignKey("branch.id", ondelete="CASCADE"), nullable=False)
    branch = relationship("Branch", back_populates="days_settings")
    
    @property
    def level(self):
        """How busy the day is: 1 quiet, 2 normal, 3 busy, or None if nobody has said it. It is written the same in the three parts of the day."""
        parts = {self.morning_intensity, self.afternoon_intensity, self.evening_intensity}
        return parts.pop() if len(parts) == 1 and parts <= {1, 2, 3} else None

    @level.setter
    def level(self, level: int):
        self.morning_intensity = self.afternoon_intensity = self.evening_intensity = level

    __table_args__ = (
        PrimaryKeyConstraint('branch_id', 'week_day'),
    )