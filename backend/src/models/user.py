from sqlalchemy import Column, Integer, String
from src.db.database import Base
from sqlalchemy.orm import relationship


class UserDB(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True)
    hashed_password = Column(String)
    role = Column(String, default="user")
    

    sessions = relationship("ChatSessionDB", back_populates="user")