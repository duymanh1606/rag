from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from typing import List
import json
import asyncio
import logging
import os
import sys
from pydantic import BaseModel
from qdrant_client import QdrantClient

from src.db.database import get_db
from src.core.auth import get_current_user
from src.models.user import UserDB
from src.models.chat_history import ChatHistory
from src.schemas.chat import ChatRequest, ChatResponse
from models_ai.generate_answer import generate_answer_with_citations
from models_ai.pipelines import generate_answer
from src.models.chat_history import ChatMessageDB, ChatSessionDB
from models_ai.evaluate_answer import is_bad_answer
from src.services.cache_manager import get_exact_cache, set_exact_cache


from models_ai.vector_ranker import rerank_results

MODELS_AI_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "models_ai"))
if MODELS_AI_PATH not in sys.path:
    sys.path.append(MODELS_AI_PATH)

from models_ai.get_embedding import get_vector_embedding
from models_ai.vector_operators import search_vectors
from models_ai.semantic_cache import get_semantic_cache, set_semantic_cache, get_semantic_collection
import models_ai.vector_operators as vo

logger = logging.getLogger(__name__)

class SessionCreateRequest(BaseModel):
    title: str

router = APIRouter(prefix="/chat", tags=["Chat"])
    
@router.get("/history", response_model = List[ChatResponse])
def get_chat_history(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: UserDB = Depends(get_current_user)
):  
    """
    Access database find user_id and return chat history"""
  
    history = db.query(ChatHistory)\
        .filter(ChatHistory.user_id == user.id)\
        .order_by(ChatHistory.created_at.desc())\
        .offset(skip)\
        .limit(limit)\
        .all()
    
    return history

@router.post("/sessions")
def create_session(request: SessionCreateRequest, db: Session=Depends(get_db), current_user=Depends(get_current_user)):
    title = request.title if len(request.title) <= 50 else f"{request.title[:47]}..."
    try:
        new_session = ChatSessionDB(user_id=current_user.id, title=title)
        db.add(new_session)
        db.commit()
        db.refresh(new_session)
    except Exception as e:
        db.rollback()
        print(f"Loi db {e}")
    return new_session

@router.get("/sessions")
def get_user_sessions(db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    """Trả về tất cả phiên chat của user, mới nhất trước."""
    sessions = db.query(ChatSessionDB).filter(
        ChatSessionDB.user_id == current_user.id
    ).order_by(ChatSessionDB.created_at.desc()).all()
    return sessions

@router.delete("/sessions/{session_id}")
def delete_session(session_id: int, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    """Xóa phiên chat (cascade xóa luôn tin nhắn bên trong)."""
    session = db.query(ChatSessionDB).filter(
        ChatSessionDB.id == session_id,
        ChatSessionDB.user_id == current_user.id
    ).first()
    if not session:
        raise HTTPException(status_code=404, detail="Không tìm thấy phiên chat")
    db.delete(session)
    db.commit()
    return {"detail": "Đã xóa phiên chat"}

@router.get("/sessions/{session_id}/messages")
def get_user_message(session_id: int, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    session = db.query(ChatSessionDB).filter(ChatSessionDB.id == session_id, ChatSessionDB.user_id == current_user.id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Không tìm thấy phiên làm việc")
    message = db.query(ChatMessageDB).filter(ChatMessageDB.session_id == session_id).order_by(
        ChatMessageDB.created_at.asc()
    ).all()
    return message

async def stream_ai_response(message: str, session_id: int, user_id: int, db: Session):
    logger.info(f"=== CHAT REQUEST === User: {user_id} | Session: {session_id} | Q: {message[:80]}")
    full_answer = ""
    try:
        # 1. Lưu tin nhắn của User vào Database
        user_msg = ChatMessageDB(session_id=session_id, role="user", content=message)
        db.add(user_msg)
        db.commit()

        # ========== THỬ LẤY TỪ L1 EXACT CACHE (REDIS) ==========
        exact_cached = get_exact_cache(message)
        if exact_cached:
            logger.info(f"L1 exact cache hit: {message[:60]}")
            full_answer = exact_cached
            yield f"data: {json.dumps({'content': full_answer}, ensure_ascii=False)}\n\n"
            return

        collection_name = os.getenv("QDRANT_COLLECTION", "pdf_documents")

        # Khởi tạo kết nối Qdrant
        qdrant_client = QdrantClient(
            host=os.getenv("QDRANT_HOST", "qdrant"),
            port=int(os.getenv("QDRANT_PORT", "6333")),
        )

        # 2. Lấy Vector Embedding của câu hỏi để kiểm tra Cache L2 và Search RAG
        query_vector = get_vector_embedding(message)
        dense_vector = query_vector.get('dense', [])
        if isinstance(dense_vector, list) and dense_vector and isinstance(dense_vector[0], list):
            dense_vector = dense_vector[0]

        # ========== THỬ LẤY TỪ L2 SEMANTIC CACHE ==========
        try:
            if qdrant_client.collection_exists(get_semantic_collection(collection_name)) == False:
                vo.create_index(qdrant_client, get_semantic_collection(collection_name), has_sparse=True)
            sem_cached = get_semantic_cache(qdrant_client, get_semantic_collection(collection_name), query_vector, message)
        except Exception:
            logger.exception("L2 semantic cache check failed, falling through to RAG")
            sem_cached = None

        if sem_cached:
            logger.info(f"L2 semantic cache hit: {message[:60]}")
            full_answer = sem_cached
            set_exact_cache(message, full_answer)
            yield f"data: {json.dumps({'content': full_answer}, ensure_ascii=False)}\n\n"
            return

        # ========== CACHE MISS -> CHẠY LUỒNG RAG THỰC TẾ ==========
        logger.info(f"=== NEW QUERY === User: {user_id} | Question: {message}")
    
        # Tìm kiếm tài liệu liên quan từ kho Qdrant
        search_results = search_vectors(
            qdrant_client,
            collection_name,
            query_vector,
            limit=20
        )

        logger.info(f"→ Found {len(search_results)} documents from Qdrant")

        reranked_results = rerank_results(query=message, search_results=search_results, top_n=10)

        logger.info(f"→ Reranked {len(reranked_results)} documents")

        # In log danh sách tài liệu tìm được ra màn hình terminal
        if reranked_results:
            for i, doc in enumerate(reranked_results):
                score = getattr(doc, 'score', getattr(doc, 'similarity', 'N/A'))
                content = getattr(doc, 'page_content', str(doc))[:250]
                logger.info(f"Doc {i+1} | Score: {score} | {content}...")
        else:
            logger.warning("NO DOCUMENTS FOUND")

        # ==================== SINH CÂU TRẢ LỜI TỪ LLM (OLLAMA) ====================
        not_save = False
        if not reranked_results or len(reranked_results) == 0:
            full_answer = "Hiện tại tôi chưa tìm thấy tài liệu phù hợp với câu hỏi của bạn."
            not_save = True
            yield f"data: {json.dumps({'content': full_answer}, ensure_ascii=False)}\n\n"
        else:
            # Gọi hàm sinh câu trả lời kèm trích dẫn (Dạng Stream từng chữ)
            for chunk in generate_answer_with_citations(reranked_results, message, mode="stream"):
                if chunk:
                    full_answer += chunk
                    yield f"data: {json.dumps({'content': chunk}, ensure_ascii=False)}\n\n"
                    
            if is_bad_answer(full_answer):
                not_save = True
        # ========== LƯU KẾT QUẢ VÀO KHO CACHE CHO LẦN SAU ==========
        if full_answer and search_results and not_save == False:
            try:
                set_exact_cache(message, full_answer)
                set_semantic_cache(qdrant_client, get_semantic_collection(collection_name), message, full_answer)
                logger.info(f"Saved to L1/L2 cache: {message[:60]}")
            except Exception:
                logger.exception("Failed to save to cache")

    except Exception as e:
        logger.error(f"Error in stream_ai_response: {str(e)}", exc_info=True)
        full_answer = "Có lỗi khi xử lý câu hỏi. Vui lòng thử lại."
        yield f"data: {json.dumps({'content': full_answer}, ensure_ascii=False)}\n\n"
    
    finally:
        # 3. Lưu câu trả lời hoàn chỉnh của AI vào DB để hiển thị ở lịch sử chat
        if full_answer.strip():
            try:
                ai_msg = ChatMessageDB(
                    session_id=session_id,
                    role="assistant",
                    content=full_answer
                )   
                db.add(ai_msg)
                db.commit()
            except Exception as e:
                db.rollback()
                logger.error(f"Save chat error: {e}")
    
    
@router.post("/stream")
async def chat_stream_endpoint(
    request: ChatRequest,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user)   
):
    "Receive questions and return AI answers via streaming"
    return StreamingResponse(
        stream_ai_response(request.message, request.session_id, current_user.id, db),
        media_type="text/event-stream"
    )
