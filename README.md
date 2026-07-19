# 🤖 RAG 

> Hệ thống RAG Chatbot — Hỏi đáp dựa trên tài liệu nội bộ, self-hosted, triển khai bằng Docker Compose.

---

## 📑 Mục lục

- [Tính năng](#-tính-năng)
- [Kiến trúc](#️-kiến-trúc)
- [Luồng xử lý RAG](#-luồng-xử-lý-rag)
- [Tech Stack](#-tech-stack)
- [Yêu cầu hệ thống](#-yêu-cầu-hệ-thống)
- [Cài đặt & Khởi chạy](#-cài-đặt--khởi-chạy)
- [Chạy local (Dev)](#-chạy-local-dev)
- [Cổng dịch vụ & Test](#-cổng-dịch-vụ--test)
- [Sử dụng](#-sử-dụng)
- [API Reference](#-api-reference)
- [Cấu trúc dự án](#-cấu-trúc-dự-án)
- [Xử lý sự cố](#️-xử-lý-sự-cố)

---

## ✨ Tính năng

| Tính năng | Mô tả |
|---|---|
| 💬 Chat AI Streaming | SSE real-time, trả lời kèm trích dẫn nguồn `[n]` |
| 📄 Upload đa định dạng | PDF, DOCX, TXT, crawl URL |
| 🔍 Hybrid Search | Dense + Sparse vectors, RRF Fusion |
| 🏆 Reranking | FlashRank (ms-marco-MultiBERT-L-12) |
| ⚡ Semantic Cache | Cache câu trả lời theo ngữ nghĩa (Qdrant L2) |
| 🧠 Answer Evaluation | Phát hiện câu trả lời từ chối/vô nghĩa |
| 🔐 Auth JWT | Đăng ký, đăng nhập, phân quyền Admin/User |
| 🛡️ Admin Dashboard | Upload, reindex, xóa tài liệu |
| 🔄 Async Worker | Xử lý tài liệu nền qua RabbitMQ |

---

## 🏗️ Kiến trúc

```text
┌──────────────────────────────────────────────────────────┐
│                  NGINX (:8080)                           │
├────────────────────┬─────────────────────────────────────┤
│  Frontend          │  Backend API (FastAPI :8000)        │
│  React + Vite      │  Auth │ Chat (SSE) │ Documents      │
│  TypeScript        │            │                        │
│  shadcn/ui         │            ▼ RabbitMQ               │
│                    │  Worker: Parse→Chunk→Embed→Qdrant   │
├────────────────────┴─────────────────────────────────────┤
│  PostgreSQL │ Qdrant │ Redis │ MinIO │ RabbitMQ │ Ollama │
└──────────────────────────────────────────────────────────┘
```

---

## 🔄 Luồng xử lý RAG

**Upload tài liệu:**
```
File/URL → MinIO + DB → RabbitMQ → Worker → Parse → Chunk (1000/200) → Embed (Dense+Sparse) → Qdrant
```

**Chat trả lời:**
```
Câu hỏi → Embedding → Semantic Cache hit? → Trả ngay
                                    miss? → Hybrid Search (20) → Rerank (top 10) → Ollama LLM (llama3) → Stream → Lưu cache
```

---

## 🧰 Tech Stack

**Backend:** FastAPI · SQLAlchemy · PyJWT · Pika (RabbitMQ) · Qdrant Client · FastEmbed · FlashRank · Ollama (llama3) · pypdf · python-docx · trafilatura

**Frontend:** React 19 · TypeScript · Vite · shadcn/ui · TailwindCSS · react-markdown · KaTeX · Recharts

**Infrastructure:** Nginx · PostgreSQL 15 · Qdrant · Redis 7 · MinIO · RabbitMQ 3 · Ollama

---

## 💻 Yêu cầu hệ thống

| | Tối thiểu | Khuyến nghị |
|---|---|---|
| RAM | 8 GB | 16 GB |
| CPU | 4 cores | 8 cores |
| Ổ cứng | 20 GB | 50 GB |
| Docker | 20.10+ | — |
| Docker Compose | 2.0+ | — |

---

## 🐳 Cài đặt & Khởi chạy

```bash
git clone <repository-url>
cd Build-AI-System
docker compose up --build        # Lần đầu mất 5-15 phút
```

Truy cập: http://localhost:8080 (Web) · http://localhost:8080/docs (Swagger)

```bash
docker compose up -d             # Chạy nền
docker compose logs -f backend   # Xem log
docker compose down              # Dừng (giữ data)
docker compose down -v           # Dừng + xóa data
docker compose up --build backend  # Rebuild 1 service
```

## 🔌 Cổng dịch vụ & Test

### Cổng mở sẵn

| Cổng | Dịch vụ | URL | Mô tả |
|---|---|---|---|
| `8080` | Nginx | http://localhost:8080 | 🌐 Web UI chính |
| `8080` | Swagger | http://localhost:8080/docs | 📖 Test API |
| `5432` | PostgreSQL | `psql -h localhost -U admin -d app_db` | 🐘 SQL DB |
| `6333` | Qdrant | http://localhost:6333/dashboard | 🔍 Vector DB Dashboard |

### Cổng cần mở thêm (thêm `ports` vào `docker-compose.yml`)

| Cổng | Dịch vụ | URL | Config cần thêm |
|---|---|---|---|
| `9000` | MinIO API | http://localhost:9000 | `"9000:9000"` |
| `9001` | MinIO Console | http://localhost:9001 | `"9001:9001"` |
| `15672` | RabbitMQ UI | http://localhost:15672 | `"15672:15672"` |
| `5672` | RabbitMQ AMQP | — | `"5672:5672"` |
| `6379` | Redis | `redis-cli -h localhost` | `"6379:6379"` |
| `11434` | Ollama API | http://localhost:11434 | `"11434:11434"` |

Ví dụ thêm vào `docker-compose.yml`:
```yaml
  minio:
    ports: ["9000:9000", "9001:9001"]
  rabbitmq:
    ports: ["5672:5672", "15672:15672"]
  redis:
    ports: ["6379:6379"]
  ollama:
    ports: ["11434:11434"]
```

### Đăng nhập Dashboard

| Dashboard | URL | User / Pass |
|---|---|---|
| MinIO Console | http://localhost:9001 | `admin` / `admin123` |
| RabbitMQ UI | http://localhost:15672 | `admin` / `admin123` |
| PostgreSQL | localhost:5432 | `admin` / `admin123` (DB: `app_db`) |

### Lệnh test nhanh

```bash
# PostgreSQL
docker compose exec db psql -U admin -d app_db -c "SELECT count(*) FROM users;"

# Qdrant collections
curl http://localhost:6333/collections | python3 -m json.tool

# Redis
docker compose exec redis redis-cli ping   # → PONG

# Ollama models
curl http://localhost:11434/api/tags | python3 -m json.tool

# RabbitMQ queues
curl -u admin:admin123 http://localhost:15672/api/queues | python3 -m json.tool

# MinIO health
curl http://localhost:9000/minio/health/live

# Backend health
curl http://localhost:8080/

# Đăng ký + Đăng nhập
curl -X POST http://localhost:8080/register -H "Content-Type: application/json" \
  -d '{"username":"test","password":"test123"}'
curl -X POST http://localhost:8080/login -H "Content-Type: application/x-www-form-urlencoded" \
  -d "username=test&password=test123"
```

---

## 🚀 Sử dụng

1. **Đăng ký** → http://localhost:8080 → Đăng ký tài khoản
2. **Đăng nhập** → Nhập username/password
3. **Tạo Admin** → http://localhost:8080/docs 
                 → Vào /register đăng ký dưới dạng {"username": "string",
                                                    "password": "string",
                                                    "role": "admin"
                                                    }
4. **Upload tài liệu** → Admin Dashboard → Upload PDF/DOCX hoặc nhập URL
5. **Chat** → Trang Chat → Đặt câu hỏi → AI trả lời streaming kèm trích dẫn `[n]`

---

## 📡 API Reference

> Swagger UI: http://localhost:8080/docs

### Auth

| Method | Endpoint | Mô tả | Auth |
|---|---|---|---|
| POST | `/register` | Đăng ký | ❌ |
| POST | `/login` | Đăng nhập → JWT token | ❌ |

### Chat

| Method | Endpoint | Mô tả | Auth |
|---|---|---|---|
| POST | `/chat/stream` | Chat SSE streaming | 🔐 Bearer |
| GET | `/chat/sessions` | Danh sách phiên chat | 🔐 Bearer |
| POST | `/chat/sessions` | Tạo phiên mới | 🔐 Bearer |
| DELETE | `/chat/sessions/{id}` | Xóa phiên | 🔐 Bearer |
| GET | `/chat/sessions/{id}/messages` | Tin nhắn trong phiên | 🔐 Bearer |
| GET | `/chat/history` | Lịch sử chat | 🔐 Bearer |

### Documents (Admin)

| Method | Endpoint | Mô tả | Auth |
|---|---|---|---|
| POST | `/admin/upload-document/` | Upload PDF/DOCX | 🔐 Admin |
| POST | `/admin/upload-url/` | Crawl URL | 🔐 Admin |
| GET | `/admin/documents` | Liệt kê tài liệu | 🔐 Admin |
| DELETE | `/admin/documents/{id}` | Xóa tài liệu | 🔐 Admin |
| POST | `/admin/documents/{id}/reindex` | Reindex 1 tài liệu | 🔐 Admin |
| POST | `/admin/documents/reindex_all` | Reindex tất cả | 🔐 Admin |

### Ví dụ curl

```bash
# Lấy token
TOKEN=$(curl -s -X POST http://localhost:8080/login \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "username=user1&password=pass123" \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['access_token'])")

# Chat
curl -N http://localhost:8080/chat/stream \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"message": "Tóm tắt tài liệu", "session_id": 1}'

# Upload file (Admin)
curl -X POST http://localhost:8080/admin/upload-document/ \
  -H "Authorization: Bearer $TOKEN" -F "file=@document.pdf"
```

---

## 📁 Cấu trúc dự án

```
Build-AI-System/
├── backend/
│   ├── main.py                    # Điểm khởi chạy FastAPI, cấu hình CORS, đăng ký router
│   ├── requirements.txt           # Danh sách thư viện Python
│   ├── Dockerfile                 # Cấu hình Docker cho backend
│   ├── src/
│   │   ├── worker.py              # Worker nền — nhận task từ RabbitMQ, xử lý tài liệu
│   │   ├── api/
│   │   │   ├── auth.py            # Đăng ký, đăng nhập (/register, /login)
│   │   │   ├── chat.py            # Chat streaming SSE, quản lý phiên chat
│   │   │   └── documents.py       # Upload, xóa, reindex tài liệu (quyền Admin)
│   │   ├── core/auth.py           # Mã hóa mật khẩu PBKDF2, tạo/giải mã JWT
│   │   ├── core/redis_client.py   # Kết nối và kiểm tra Redis
│   │   ├── db/database.py         # Khởi tạo SQLAlchemy engine và session
│   │   ├── models/                # Các bảng CSDL: User, Document, ChatSession, ChatMessage
│   │   ├── schemas/               # Định nghĩa dữ liệu vào/ra (Pydantic)
│   │   └── services/              # Quản lý cache Redis (L1), dịch vụ RAG
│   └── models_ai/
│       ├── pipelines.py           # Luồng RAG chính: Cache → Tìm kiếm → Xếp hạng → Sinh trả lời
│       ├── generate_answer.py     # Gọi Ollama Local sinh câu trả lời streaming kèm trích dẫn
│       ├── evaluate_answer.py     # Phát hiện câu trả lời từ chối/vô nghĩa từ LLM
│       ├── semantic_cache.py      # Bộ nhớ đệm ngữ nghĩa L2 (lưu trên Qdrant)
│       ├── create_prompt.py       # Xây dựng prompt hệ thống cho LLM
│       ├── file_chunking.py       # Chia nhỏ văn bản (1000 ký tự, chồng lấp 200)
│       ├── file_embedding.py      # Tạo vector dày đặc (nomic-embed-text, 768 chiều)
│       ├── file_sparse_embedding.py # Tạo vector thưa (BM25, FastEmbed)
│       ├── vector_operators.py    # Thao tác Qdrant: tạo index, thêm/xóa/tìm vector (RRF)
│       ├── vector_ranker.py       # Xếp hạng lại kết quả bằng FlashRank
│       ├── pdf_parser.py          # Đọc và trích xuất nội dung file PDF
│       ├── docx_parser.py         # Đọc và trích xuất nội dung file DOCX
│       ├── web_parser.py          # Thu thập nội dung từ URL (crawl web)
│       ├── text_parser.py         # Đọc file văn bản TXT
│       ├── parser_registry.py     # Tự động nhận diện loại file và chọn parser phù hợp
│       └── ...
├── frontend/
│   ├── src/
│   │   ├── App.tsx                # Giao diện chính — màn hình Chat và Admin
│   │   ├── components/
│   │   │   ├── AdminPanel.tsx     # Bảng điều khiển Admin (upload, quản lý tài liệu)
│   │   │   └── ui/                # Bộ component giao diện shadcn/ui (~46 file)
│   │   └── lib/                   # Quản lý trạng thái, hàm tiện ích, xử lý lỗi
│   ├── Dockerfile                 # Build nhiều giai đoạn → phục vụ qua Nginx
│   └── package.json               # Danh sách thư viện Node.js
├── deploy/nginx/nginx.conf        # Cấu hình Nginx phân luồng request (proxy ngược)
├── docker-compose.yml            
└── README.md                      
```

---

## 🛠️ Xử lý sự cố

| Vấn đề | Giải pháp |
|---|---|
| Ollama không tải model | `docker compose exec ollama ollama pull nomic-embed-text` |
| DB không kết nối | `docker compose ps db` → kiểm tra healthy |
| Worker kẹt PENDING | `docker compose logs -f worker` → `docker compose restart worker` |
| Qdrant lỗi collection | `curl -X DELETE http://localhost:6333/collections/pdf_documents` → reindex |
| Frontend trắng | `docker compose up --build frontend` |
| Port bị chiếm | `sudo lsof -i :8080` → đổi port trong docker-compose.yml |
| Docker hết dung lượng | `docker system prune -a` |
| Cache trả sai | `curl -X DELETE http://localhost:6333/collections/semantic_pdf_documents` |
| Ollama LLM lỗi | Kiểm tra Ollama đang chạy: `docker compose exec ollama ollama list` |

---

## ⚠️ Lưu ý bảo mật (Production)

- Đổi tất cả mật khẩu mặc định (`admin123`) trong `docker-compose.yml`
- Đổi JWT Secret: `export SECRET_KEY="$(openssl rand -hex 32)"`
- Ollama chạy local, không cần API key — đảm bảo model đã được pull (`ollama pull llama3`)
- Chỉ expose port `8080` ra ngoài, đóng các port debug
- Bật HTTPS trong Nginx

---

