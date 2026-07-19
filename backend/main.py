from fastapi import FastAPI
import os
import logging
from minio import Minio
from fastapi.middleware.cors import CORSMiddleware


from src.db.database import Base, engine, init_db
from src.core.redis_client import ping_redis
from src.api.auth import router as auth_router
from src.api.documents import router as documents_router
from src.api.chat import router as chat_router

app = FastAPI(title="Build AI System Backend")

app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"https://.*\.ngrok-free\.app|https://.*\.ngrok\.app|http://localhost:5173|http://127\.0\.0\.1:5173",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)


app.include_router(auth_router)
app.include_router(documents_router)
app.include_router(chat_router)

MINIO_ENDPOINT = os.getenv("MINIO_ENDPOINT", "minio:9000")
MINIO_ACCESS = os.getenv("MINIO_ACCESS_KEY", "admin")
MINIO_SECRET = os.getenv("MINIO_SECRET_KEY", "admin123")
MINIO_BUCKET = os.getenv("MINIO_BUCKET", "knowledge-base")

logger = logging.getLogger(__name__)

@app.on_event("startup")
def startup_event():
    # ensure DB/tables and run best-effort schema fixes
    try:
        init_db()
    except Exception:
        logger.exception("Database initialization failed on startup")
    
    if ping_redis():
        logger.info("Redis connection OK")
    else:
        logger.warning("Redis not available — cache layer will be skipped")

    try:
        minio_client = Minio(MINIO_ENDPOINT, access_key=MINIO_ACCESS, secret_key=MINIO_SECRET, secure=False)
        try:
            if not minio_client.bucket_exists(MINIO_BUCKET):
                minio_client.make_bucket(MINIO_BUCKET)
        except Exception:
            # best-effort: bucket may already exist or MinIO not reachable yet
            pass
        app.state.minio_client = minio_client
        logger.info("MinIO client initialized")
    except Exception:
        logger.exception("Failed to initialize MinIO client on startup")


@app.get("/")
def read_root():
    return {"message": "Truy cập /docs để test."}