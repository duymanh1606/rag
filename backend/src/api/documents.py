import json
import os
import uuid
import pika
import tempfile
import logging
from fastapi import APIRouter, UploadFile, File, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session
from src.db.database import get_db
from src.models.document import Document
from src.models.user import UserDB
from src.core.auth import get_current_user, require_admin
from src.services.cache_manager import invalidate_all_exact_cache

router = APIRouter(prefix="/admin", tags=["documents"])

# ====CẤU HÌNH KẾT NỐI (đọc từ env, fallback về mặc định)====
MINIO_ENDPOINT = os.getenv("MINIO_ENDPOINT", "localhost:9000")
MINIO_ACCESS = os.getenv("MINIO_ACCESS_KEY", "admin")
MINIO_SECRET = os.getenv("MINIO_SECRET_KEY", "admin123")
MINIO_BUCKET = os.getenv("MINIO_BUCKET", "knowledge-base")

RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "localhost")
RABBITMQ_PORT = int(os.getenv("RABBITMQ_PORT", "5672"))
RABBITMQ_USER = os.getenv("RABBITMQ_USER", "admin")
RABBITMQ_PASS = os.getenv("RABBITMQ_PASS", "admin123")
RABBITMQ_QUEUE = os.getenv("RABBITMQ_QUEUE", "pdf_process_queue")

# NOTE: MinIO client is initialized in FastAPI startup and exposed on
# `request.app.state.minio_client`. This avoids attempting connections at
# import time (prevents crashes when MinIO isn't ready).

logger = logging.getLogger(__name__)


# ====HELPER: GỬI TASK VÀO RABBITMQ====
def send_to_rabbitmq(document_id: int):
    credentials = pika.PlainCredentials(RABBITMQ_USER, RABBITMQ_PASS)
    connection = pika.BlockingConnection(
        pika.ConnectionParameters(RABBITMQ_HOST, RABBITMQ_PORT, "/", credentials)
    )
    channel = connection.channel()
    channel.queue_declare(queue=RABBITMQ_QUEUE, durable=True)
    channel.basic_publish(
        exchange="",
        routing_key=RABBITMQ_QUEUE,
        body=json.dumps({"type": "process", "document_id": document_id}),
    )
    connection.close()


def send_rabbit_message(msg: dict):
    """Gửi message tuỳ biến vào queue RabbitMQ.
    Message nên có schema: {"type": "process|reindex|delete|reindex_all", "document_id": ...}
    """
    credentials = pika.PlainCredentials(RABBITMQ_USER, RABBITMQ_PASS)
    connection = pika.BlockingConnection(
        pika.ConnectionParameters(RABBITMQ_HOST, RABBITMQ_PORT, "/", credentials)
    )
    channel = connection.channel()
    channel.queue_declare(queue=RABBITMQ_QUEUE, durable=True)
    channel.basic_publish(exchange="", routing_key=RABBITMQ_QUEUE, body=json.dumps(msg))
    connection.close()


# ====ENDPOINT 1: UPLOAD FILE (PDF/DOCX)====
@router.post("/upload-document/")
async def upload_document(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(require_admin),
    request: Request = None,
):
    # Only accept specific extensions
    file_ext = file.filename.split(".")[-1].lower()
    if file_ext not in ["pdf", "docx"]:
        raise HTTPException(status_code=400, detail="Chỉ chấp nhận file PDF và DOCX")

    unique_filename = f"{uuid.uuid4()}_{file.filename}"

    # Get MinIO client created at app startup
    minio_client = getattr(request.app.state, "minio_client", None)
    if minio_client is None:
        logger.error("MinIO client not initialized")
        raise HTTPException(status_code=500, detail="Storage not available")

    tmp_path = None
    try:
        # Stream upload to a temporary file to get a stable file path
        with tempfile.NamedTemporaryFile(delete=False) as tmp:
            tmp_path = tmp.name
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                tmp.write(chunk)

        # Upload local temp file to MinIO (fput_object knows the file length)
        minio_client.fput_object(
            bucket_name=MINIO_BUCKET,
            object_name=unique_filename,
            file_path=tmp_path,
            content_type=file.content_type,
        )

        # 2. Lưu metadata vào PostgreSQL
        new_doc = Document(
            filename=file.filename,
            source_type=file_ext,
            uploader_id=current_user.username,
            minio_path=unique_filename,
            status="PENDING",
        )
        db.add(new_doc)
        db.commit()
        db.refresh(new_doc)

        # 3. Đẩy task vào RabbitMQ cho Worker xử lý
        try:
            send_to_rabbitmq(new_doc.id)
        except Exception:
            logger.exception("Failed to enqueue task for document %s", new_doc.id)

        invalidate_all_exact_cache()

        return {
            "message": "Đã lưu file và hệ thống AI đang xử lý!",
            "document_id": new_doc.id,
            "status": new_doc.status,
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Upload failed: %s", e)
        # If upload failed before DB insert, ensure no dangling file
        raise HTTPException(status_code=500, detail="Upload failed")
    finally:
        # Clean up temp file
        try:
            if tmp_path and os.path.exists(tmp_path):
                os.remove(tmp_path)
        except Exception:
            pass


# ====ENDPOINT 2: UPLOAD URL (web)====
class UrlRequest(BaseModel):
    url: str


@router.post("/upload-url/")
async def upload_url(payload: UrlRequest, db: Session = Depends(get_db), current_user: UserDB = Depends(require_admin)):
    try:
        # 1. Lưu URL vào PostgreSQL (không có minio_path vì không có file vật lý)
        new_doc = Document(
            filename=payload.url,
            source_type="web",
            uploader_id=current_user.username,
            minio_path=None,
            status="PENDING",
        )
        db.add(new_doc)
        db.commit()
        db.refresh(new_doc)

        # 2. Đẩy task vào RabbitMQ cho Worker xử lý
        try:
            send_to_rabbitmq(new_doc.id)
        except Exception:
            logger.exception("Failed to enqueue URL task for document %s", new_doc.id)

        invalidate_all_exact_cache()

        return {
            "message": "Đã nhận URL và hệ thống AI đang xử lý!",
            "document_id": new_doc.id,
            "status": new_doc.status,
        }
    except Exception as e:
        logger.exception("Failed to save URL document: %s", e)
        raise HTTPException(status_code=500, detail="Could not save URL")


@router.delete("/documents/{doc_id}")
def delete_document(doc_id: int, db: Session = Depends(get_db), current_user: UserDB = Depends(require_admin)):
    """Admin: xóa tài liệu (soft delete qua status + enqueue message để xóa points trong Qdrant).
    - Không xóa file MinIO tự động ở đây (có thể thêm nếu cần).
    """
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    # Đánh dấu deleted bằng status
    doc.status = "DELETED"
    db.commit()

    # Enqueue delete message để worker thực hiện xóa trong Qdrant
    try:
        send_rabbit_message({"type": "delete", "document_id": doc_id})
    except Exception:
        logger.exception("Failed to enqueue delete message for %s", doc_id)

    invalidate_all_exact_cache()

    return {"message": "Document marked deleted and delete enqueued", "document_id": doc_id}


@router.post("/documents/{doc_id}/reindex")
def reindex_document(doc_id: int, db: Session = Depends(get_db), current_user: UserDB = Depends(require_admin)):
    """Admin: enqueue một job reindex cho document cụ thể."""
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    try:
        send_rabbit_message({"type": "reindex", "document_id": doc_id})
    except Exception:
        logger.exception("Failed to enqueue reindex message for %s", doc_id)
        raise HTTPException(status_code=500, detail="Could not enqueue reindex")

    invalidate_all_exact_cache()

    return {"message": "Reindex enqueued", "document_id": doc_id}


@router.post("/documents/reindex_all")
def reindex_all(db: Session = Depends(get_db), current_user: UserDB = Depends(require_admin)):
    """Admin: enqueue reindex cho tất cả document hiện có (không phân biệt status).
    Lưu ý: có thể tốn thời gian/queue; có thể cải tiến bằng batching.
    """
    docs = db.query(Document).all()
    count = 0
    for d in docs:
        try:
            send_rabbit_message({"type": "reindex", "document_id": d.id})
            count += 1
        except Exception:
            logger.exception("Failed to enqueue reindex for %s", d.id)

    invalidate_all_exact_cache()

    return {"message": f"Enqueued reindex for {count} documents"}


@router.get("/documents")
def list_documents(
    status_filter: str = None,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(require_admin),
):
    """Admin: liệt kê tất cả tài liệu đã upload."""
    query = db.query(Document)
    if status_filter:
        query = query.filter(Document.status == status_filter)
    docs = query.order_by(Document.uploaded_at.desc()).all()
    return [
        {
            "id": d.id,
            "filename": d.filename,
            "source_type": d.source_type,
            "uploader_id": d.uploader_id,
            "status": d.status,
            "uploaded_at": d.uploaded_at.isoformat() if d.uploaded_at else None,
        }
        for d in docs
    ]
