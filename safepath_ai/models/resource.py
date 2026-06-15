from sqlalchemy import Column, Integer, String, Text
from safepath_ai.database import Base

class Resource(Base):
    __tablename__ = "resources"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    category = Column(String, nullable=False)
    description = Column(Text, nullable=False)
    contact_info = Column(String, nullable=True)
    website = Column(String, nullable=True)
