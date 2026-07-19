from pydantic import BaseModel, Field
from typing import List, Optional

class ChatRequest(BaseModel):
    session_id: int
    message: str = Field(..., min_length=1, max_length=1000)
    
class ChatResponse(BaseModel):
    id: int
    session_id: int
    message: str
    answer: str
    
    class Config:
        from_attributes = True