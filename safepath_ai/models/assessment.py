from sqlalchemy import Column, Integer, String, DateTime, Text
from datetime import datetime
from safepath_ai.database import Base

class SafetyAssessment(Base):
    __tablename__ = "safety_assessments"

    id = Column(Integer, primary_key=True, index=True)
    answers_json = Column(Text, nullable=False)  # JSON formatted answers
    score = Column(Integer, nullable=False)
    result_concern = Column(String, nullable=False)  # Low Concern, Moderate Concern, High Concern
    created_at = Column(DateTime, default=datetime.utcnow)
