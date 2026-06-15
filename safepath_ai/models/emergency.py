from sqlalchemy import Column, Integer, String, Text
from safepath_ai.database import Base

class EmergencyGuidance(Base):
    __tablename__ = "emergency_guidance"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    content = Column(Text, nullable=False)
    step_order = Column(Integer, default=0)
