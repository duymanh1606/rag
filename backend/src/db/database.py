import os
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy import inspect, text

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://admin:admin123@build-ai-system-db-1:5432/app_db",
)

engine = create_engine(
    DATABASE_URL,
    pool_size=10,       # số connection duy trì thường trực trong pool
    max_overflow=20,    # số connection tạm thời thêm khi pool đầy
    pool_timeout=30,    # giây chờ lấy connection trước khi raise error
    pool_recycle=1800,  # tái tạo connection sau 30 phút, tránh PostgreSQL đóng idle
    pool_pre_ping=True, # kiểm tra connection còn sống trước khi dùng
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    """Tạo tất cả bảng. Gọi một lần khi app khởi động."""
    from src.models import user, document# noqa: F401
    from src.models.chat_history import ChatMessageDB, ChatSessionDB, ChatHistory
    # Create tables if they don't exist
    Base.metadata.create_all(bind=engine)

    # Best-effort schema fix: ensure `source_type` column exists on `documents`
    try:
        inspector = inspect(engine)
        if 'documents' in inspector.get_table_names():
            cols = [c['name'] for c in inspector.get_columns('documents')]
            if 'source_type' not in cols:
                with engine.begin() as conn:
                    conn.execute(text('ALTER TABLE documents ADD COLUMN source_type VARCHAR'))
            # Ensure `uuid` column exists and populate missing values
            if 'uuid' not in cols:
                try:
                    with engine.begin() as conn:
                        # Add uuid column as VARCHAR; populate next
                        conn.execute(text('ALTER TABLE documents ADD COLUMN uuid VARCHAR'))
                except Exception:
                    pass
                # Populate uuid for existing rows using Python-generated UUIDs
                try:
                    from uuid import uuid4
                    with engine.begin() as conn:
                        result = conn.execute(text("SELECT id FROM documents WHERE uuid IS NULL"))
                        rows = result.fetchall()
                        for r in rows:
                            new_uuid = str(uuid4())
                            conn.execute(
                                text("UPDATE documents SET uuid = :u WHERE id = :i"),
                                {"u": new_uuid, "i": r[0]},
                            )
                except Exception:
                    pass
    except Exception:
        # Don't crash the app for schema-fix failures; this is best-effort.
        pass
