from sqlalchemy.orm import Session
from src.models.chat_history import ChatHistory
import asyncio
from models_ai.generate_answer import generate_answer_with_citations

async def stream_chat_logic(question: str, user_id: int, db: Session):
    full_answer = ""
    generator = generate_answer_with_citations(question=question)
    
    for word in generator:
        full_answer += word
        yield f"data: {word}\n\n"
        
        await asyncio.sleep(0.01) 
        
    try: 
        new_chat = ChatHistory(
            user_id=user_id,
            question=question,
            answer=full_answer
        )
        db.add(new_chat)
        db.commit()
    except Exception as e:
        db.rollback()
        print(f"Don't save database {str(e)}\n")
    
        
        
        
    