import datetime
import uuid
from sqlalchemy import Column, Integer, String, DateTime
from src.db.database import Base


class Document(Base):
    __tablename__ = "documents"
    id = Column(Integer, primary_key=True, index=True)
    filename = Column(String, index=True)
    # Ghi rõ loại nguồn: 'pdf', 'docx', 'web', ...
    source_type = Column(String)          # "pdf", "docx", "web"
    uploader_id = Column(String)
    minio_path = Column(String, nullable=True)
    status = Column(String, default="PENDING")
    uploaded_at = Column(DateTime, default=datetime.datetime.utcnow)

    # UUID ổn định cho mỗi tài liệu — dùng làm external id cho Qdrant
    # - Kiểu String để giữ tương thích với DB không hỗ trợ uuid type
    # - Mặc định tạo ra UUID trên phía ứng dụng khi tạo object
    uuid = Column(String, unique=True, index=True, default=lambda: str(uuid.uuid4()))
