import pika
import json
import os
import sys
import logging
from minio import Minio
from qdrant_client import QdrantClient
from qdrant_client.http import models as rest
from src.db.database import SessionLocal
from src.models.document import Document
import uuid
from models_ai.semantic_cache import get_semantic_collection

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s [worker] %(message)s",
)
logger = logging.getLogger(__name__)

# Try to import models_ai pipeline modules (safe to run even if not available)
MODELS_AI_AVAILABLE = False
try:
    MODELS_AI_PATH = os.path.join(os.path.dirname(__file__), '..', '..', 'models_ai')
    if MODELS_AI_PATH not in sys.path:
        sys.path.append(MODELS_AI_PATH)

    from models_ai.parser_registry import ParserRegistry
    from models_ai.file_chunking import chunk_text
    from models_ai.file_embedding import embed_chunks
    from models_ai.file_sparse_embedding import embed_sparse_chunks
    from models_ai.vector_operators import create_index, add_vectors, VECTOR_SIZE, delete_points_by_doc_uuid

    MODELS_AI_AVAILABLE = True
    logger.info("models_ai pipeline modules loaded successfully")
except Exception as _e:
    logger.error("models_ai not available: %s", _e, exc_info=True)

# ====CẤU HÌNH (đọc từ env, fallback về mặc định)====
MINIO_ENDPOINT = os.getenv("MINIO_ENDPOINT", "localhost:9000")
MINIO_ACCESS = os.getenv("MINIO_ACCESS_KEY", "admin")
MINIO_SECRET = os.getenv("MINIO_SECRET_KEY", "admin123")
MINIO_BUCKET = os.getenv("MINIO_BUCKET", "knowledge-base")

RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "localhost")
RABBITMQ_PORT = int(os.getenv("RABBITMQ_PORT", "5672"))
RABBITMQ_USER = os.getenv("RABBITMQ_USER", "admin")
RABBITMQ_PASS = os.getenv("RABBITMQ_PASS", "admin123")
RABBITMQ_QUEUE = os.getenv("RABBITMQ_QUEUE", "pdf_process_queue")

# MinIO client (worker runs as separate process so init here is fine)
minio_client = Minio(MINIO_ENDPOINT, access_key=MINIO_ACCESS, secret_key=MINIO_SECRET, secure=False)
try:
    if not minio_client.bucket_exists(MINIO_BUCKET):
        minio_client.make_bucket(MINIO_BUCKET)
except Exception:
    pass

os.makedirs("temp_files", exist_ok=True)

# Qdrant setup
qdrant_client = QdrantClient(host=os.getenv("QDRANT_HOST", "localhost"), port=int(os.getenv("QDRANT_PORT", 6333)))
COLLECTION_NAME = os.getenv("QDRANT_COLLECTION", "pdf_documents")
try:
    if MODELS_AI_AVAILABLE:
        # Use models_ai helper to create collection with correct VECTOR_SIZE
        create_index(qdrant_client, COLLECTION_NAME, True, VECTOR_SIZE)
        create_index(qdrant_client, get_semantic_collection(COLLECTION_NAME), True, VECTOR_SIZE)
    else:
        collections = qdrant_client.get_collections().collections
        if not any(c.name == COLLECTION_NAME for c in collections):
            qdrant_client.create_collection(
                collection_name=COLLECTION_NAME,
                vectors_config={
                    'dense': rest.VectorParams(size=768, distance=rest.Distance.COSINE)
                },
                sparse_vectors_config={
                    'sparse': rest.SparseVectorParams(modifier=rest.Modifier.IDF)
                }
            )
            logger.info("Initialized Qdrant collection: %s", COLLECTION_NAME)
except Exception as e:
    logger.warning("Failed to initialize Qdrant collection: %s", e)


def process_message(ch, method, properties, body):
    # ====KHỐI 3: LUỒNG CHẠY CỦA WORKER====
    # 1. Nhận message từ RabbitMQ
    # 2. Lấy document từ DB
    # 3. Kiểm tra trạng thái: chỉ xử lý khi PENDING
    # 4. Đánh dấu PROCESSING
    # 5. Nếu có minio_path: tải file từ MinIO; nếu không: dùng filename (URL)
    # 6. Gọi AI module -> process_document(...)
    # 7. Cập nhật trạng thái SUCCESS/FAILED
    # 8. Dọn file tạm
    # 9. ACK cho RabbitMQ
    print("[*] Có nhận được tin nhắn từ API...")
    db = None
    doc = None
    try:
        # 1. Nhận message từ RabbitMQ
        message = json.loads(body)
        msg_type = message.get("type", "process")
        doc_id = message.get("document_id")
        print(f"[*] Nhận message type={msg_type} document_id={doc_id}")

        # 2. Lấy Document từ DB
        db = SessionLocal()
        doc = db.query(Document).filter(Document.id == doc_id).first()
        if not doc:
            print("[!] Không tìm thấy document")
            ch.basic_ack(delivery_tag=method.delivery_tag)
            return

        # Nếu document chưa có uuid, tạo và lưu lại (1 lần duy nhất)
        if not getattr(doc, "uuid", None):
            try:
                doc.uuid = str(uuid.uuid4())
                db.commit()
            except Exception:
                db.rollback()

        # 3. Xử lý theo loại message
        # - 'process': xử lý tài liệu mới (chỉ khi PENDING)
        # - 'reindex': tái tạo index cho tài liệu (không cần PENDING)
        # - 'delete': xóa points Qdrant của tài liệu
        if msg_type == "process":
            # Kiểm tra trạng thái (API lưu 'PENDING')
            if (doc.status or "").upper() != "PENDING":
                print("[!] Document không ở trạng thái PENDING → bỏ qua")
                ch.basic_ack(delivery_tag=method.delivery_tag)
                return
            # Đánh dấu: đang xử lý (PROCESSING)
            doc.status = "PROCESSING"
            db.commit()
        elif msg_type == "reindex":
            # Đánh dấu: đang xử lý (PROCESSING)
            doc.status = "PROCESSING"
            db.commit()
            # KHÔNG xóa vector cũ ở đây — sẽ xóa SAU khi embed thành công
            # để tránh mất dữ liệu nếu embedding thất bại giữa chừng
        elif msg_type == "delete":
            # Xóa points trong Qdrant và đánh dấu DELETED
            try:
                if MODELS_AI_AVAILABLE:
                    delete_points_by_doc_uuid(qdrant_client, COLLECTION_NAME, doc.uuid)
                else:
                    flt = rest.Filter(must=[rest.FieldCondition(key="doc_uuid", match=rest.MatchValue(value=doc.uuid))])
                    qdrant_client.delete(collection_name=COLLECTION_NAME, filter=flt)
                doc.status = "DELETED"
                db.commit()
            except Exception:
                logging.getLogger(__name__).exception("Failed to delete points for %s", doc.uuid)
            ch.basic_ack(delivery_tag=method.delivery_tag)
            return
        else:
            print(f"[!] Loại message không hỗ trợ: {msg_type}")
            ch.basic_ack(delivery_tag=method.delivery_tag)
            return

        # 5. Chuẩn bị input cho AI: file từ MinIO hoặc URL/text
        if doc.minio_path:
            local_file_path = f"temp_files/{doc.id}_{doc.filename}"
            print("[*] Đang tải file từ MinIO...")
            minio_client.fget_object(bucket_name=MINIO_BUCKET, object_name=doc.minio_path, file_path=local_file_path)
            print(f"[*] File tải xong: {local_file_path}")
            ai_input = local_file_path
        else:
            ai_input = doc.filename
            print(f"[*] Không có minio_path, sử dụng filename làm input: {ai_input}")

        # 6. Gọi AI xử lý tài liệu (external integration)
        print("[*] Gọi AI xử lý...")
        is_success = False
        if MODELS_AI_AVAILABLE:
            try:
                logger.info("AI pipeline start document_id=%s filename=%s source_type=%s", doc.id, doc.filename, doc.source_type)
                registry = ParserRegistry()

                # Build parser source descriptor
                if doc.minio_path:
                    source = {
                        "path": local_file_path,
                        "content_type": (doc.source_type or "").lower(),
                        "source_name": doc.filename,
                    }
                else:
                    # URL or raw text
                    if (doc.source_type or "").lower() == "web":
                        source = {"url": doc.filename, "source_type": "web"}
                    else:
                        source = {"text": doc.filename, "source_type": "text"}

                logger.info("Selecting parser for source=%s", source)
                parser = registry.get_parser(source)
                logger.info("Parser selected: %s", parser.__class__.__name__)
                logger.info("Parsing document...")
                units = parser.parse(source)
                logger.info("Parse completed: units=%s", len(units))

                # Normalize parser output to pages_data expected by chunk_text
                pages_data = []
                for u in units:
                    content = u.get("text") or u.get("content") or ""
                    metadata = {k: v for k, v in u.items() if k not in ("text", "content")}
                    pages_data.append({"content": content, "metadata": metadata})

                # Chunk and embed
                logger.info("Chunking parsed content...")
                chunks, metadata_list = chunk_text(pages_data)
                logger.info("Chunking completed: chunks=%s metadata=%s", len(chunks), len(metadata_list))
                if not chunks:
                    raise RuntimeError("Chunking returned empty chunks")
                # Attach doc id and doc_uuid vào metadata cho mỗi chunk để dễ truy vết và xóa
                for m in metadata_list:
                    m["doc_id"] = doc.id
                    m["doc_uuid"] = doc.uuid

                logger.info("Dense embedding start: chunks=%s", len(chunks))
                embeddings = embed_chunks(chunks)
                logger.info("Dense embedding completed: vectors=%s", len(embeddings) if embeddings else 0)
                logger.info("Sparse embedding start: chunks=%s", len(chunks))
                sparse_embeddings = embed_sparse_chunks(chunks)
                logger.info("Sparse embedding completed: vectors=%s", len(sparse_embeddings) if sparse_embeddings else 0)
                if not embeddings or not sparse_embeddings:
                    raise RuntimeError(
                        "Embedding failed or returned empty "
                        f"(dense={len(embeddings) if embeddings else 0}, "
                        f"sparse={len(sparse_embeddings) if sparse_embeddings else 0}, "
                        f"chunks={len(chunks)})"
                    )
                if len(embeddings) != len(chunks) or len(sparse_embeddings) != len(chunks):
                    raise RuntimeError(
                        "Embedding count does not match chunk count "
                        f"(dense={len(embeddings)}, sparse={len(sparse_embeddings)}, chunks={len(chunks)})"
                    )

                # Ensure collection exists and upsert vectors
                try:
                    logger.info("Ensuring Qdrant collection exists: %s", COLLECTION_NAME)
                    create_index(qdrant_client, COLLECTION_NAME, True, VECTOR_SIZE)
                except Exception:
                    logger.exception("Failed to ensure Qdrant collection exists")
                    raise

                # Xóa vector cũ SAU KHI embed thành công (chỉ với reindex)
                # Đặt ở đây để tránh mất dữ liệu nếu embed thất bại
                if msg_type == "reindex" and MODELS_AI_AVAILABLE:
                    try:
                        delete_points_by_doc_uuid(qdrant_client, COLLECTION_NAME, doc.uuid)
                        logger.info("Deleted old vectors for reindex doc_uuid=%s", doc.uuid)
                    except Exception:
                        logger.exception("Failed to delete old vectors for reindex %s", doc.uuid)

                logger.info("Upserting vectors to Qdrant collection=%s count=%s", COLLECTION_NAME, len(chunks))
                try:
                    add_vectors(qdrant_client, COLLECTION_NAME, embeddings, sparse_embeddings, chunks, metadata_list)
                    logger.info("Vectors upserted successfully to Qdrant")
                except Exception as e:
                    logger.exception("Failed to upsert vectors to Qdrant: %s", e)
                    raise
                logger.info("AI pipeline completed document_id=%s", doc.id)
                is_success = True
            except Exception as e:
                logger.exception("AI pipeline failed: %s", e)
                is_success = False
        else:
            # fallback mock processing
            import time
            time.sleep(2)
            is_success = True

        # 7. Cập nhật trạng thái theo kết quả AI
        if is_success:
            doc.status = "SUCCESS"
            logger.info("[*] Xử lý thành công!")
        else:
            doc.status = "FAILED"
            logger.error("[!] Xử lý thất bại!")
        db.commit()

        # 8. Dọn file tạm nếu có
        try:
            if doc.minio_path and os.path.exists(local_file_path):
                os.remove(local_file_path)
                logger.info("[*] Đã xóa file tạm")
        except Exception:
            pass

        # 9. ACK trả về RabbitMQ để không requeue
        ch.basic_ack(delivery_tag=method.delivery_tag)
        logger.info("[*] Hoàn thành!")
    except Exception as e:
        print(f"[!] Lỗi trong quá trình xử lý {e}")
        try:
            if doc is not None:
                doc.status = "FAILED"
                db.commit()
        except Exception:
            pass
        ch.basic_ack(delivery_tag=method.delivery_tag)
    finally:
        if db:
            db.close()


def start_worker():
    logger.info(
        "Connecting RabbitMQ host=%s port=%s queue=%s minio=%s qdrant=%s:%s db=%s",
        RABBITMQ_HOST,
        RABBITMQ_PORT,
        RABBITMQ_QUEUE,
        MINIO_ENDPOINT,
        os.getenv("QDRANT_HOST", "localhost"),
        os.getenv("QDRANT_PORT", 6333),
        os.getenv("DATABASE_URL", "<default>"),
    )
    credentials = pika.PlainCredentials(RABBITMQ_USER, RABBITMQ_PASS)
    connection = pika.BlockingConnection(pika.ConnectionParameters(RABBITMQ_HOST, RABBITMQ_PORT, '/', credentials, heartbeat=0))
    channel = connection.channel()
    channel.queue_declare(queue=RABBITMQ_QUEUE, durable=True)
    channel.basic_consume(queue=RABBITMQ_QUEUE, on_message_callback=process_message, auto_ack=False)
    print("[*] Worker đang chạy...")
    channel.start_consuming()


if __name__ == "__main__":
    start_worker()
