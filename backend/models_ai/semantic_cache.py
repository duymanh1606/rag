from qdrant_client import QdrantClient
from qdrant_client.http import models
import models_ai.vector_operators as vo
from models_ai.get_embedding import get_vector_embedding
import uuid
import os
import re
from difflib import SequenceMatcher

THRESHOLD = float(os.getenv("SEMANTIC_CACHE_THRESHOLD", "0.92"))
TEXT_THRESHOLD = float(os.getenv("SEMANTIC_CACHE_TEXT_THRESHOLD", "0.82"))
MIN_TOKEN_JACCARD = float(os.getenv("SEMANTIC_CACHE_MIN_TOKEN_JACCARD", "0.70"))
MIN_BIDIRECTIONAL_OVERLAP = float(os.getenv("SEMANTIC_CACHE_MIN_BIDIRECTIONAL_OVERLAP", "0.75"))
SHORT_QUERY_TOKEN_LIMIT = int(os.getenv("SEMANTIC_CACHE_SHORT_QUERY_TOKEN_LIMIT", "4"))
SHORT_QUERY_MIN_TOKEN_JACCARD = float(os.getenv("SEMANTIC_CACHE_SHORT_QUERY_MIN_TOKEN_JACCARD", "0.8"))
CACHE_SEARCH_LIMIT = int(os.getenv("SEMANTIC_CACHE_SEARCH_LIMIT", "10"))
QUESTION_FILLER_TOKENS = {
    "a",
    "cho",
    "em",
    "giup",
    "minh",
    "nha",
    "nhe",
    "nhi",
    "toi",
    "voi",
    "vay",
    "\u1ea1",
    "gi\u00fap",
    "m\u00ecnh",
    "nh\u00e9",
    "nh\u1ec9",
    "t\u00f4i",
    "v\u1edbi",
    "v\u1eady",
}

def _normalize_text(text):
    tokens = re.findall(r"\w+", (text or "").lower(), flags=re.UNICODE)
    return " ".join(token for token in tokens if token not in QUESTION_FILLER_TOKENS)

def _question_text_score(query_text, cached_question):
    normalized_query = _normalize_text(query_text)
    normalized_cached = _normalize_text(cached_question)

    if not normalized_query or not normalized_cached:
        return 0.0

    if normalized_query == normalized_cached:
        return 1.0

    query_tokens = set(normalized_query.split())
    cached_tokens = set(normalized_cached.split())
    intersection = len(query_tokens & cached_tokens)
    union = len(query_tokens | cached_tokens)

    jaccard = intersection / union if union else 0.0
    query_overlap = intersection / len(query_tokens) if query_tokens else 0.0
    cached_overlap = intersection / len(cached_tokens) if cached_tokens else 0.0
    bidirectional_overlap = min(query_overlap, cached_overlap)
    sequence = SequenceMatcher(None, normalized_query, normalized_cached).ratio()

    return min(sequence, (jaccard + bidirectional_overlap) / 2)

def _question_text_match(query_text, cached_question):
    normalized_query = _normalize_text(query_text)
    normalized_cached = _normalize_text(cached_question)

    if not normalized_query or not normalized_cached:
        return False, 0.0

    if normalized_query == normalized_cached:
        return True, 1.0

    query_tokens = set(normalized_query.split())
    cached_tokens = set(normalized_cached.split())
    intersection = len(query_tokens & cached_tokens)
    union = len(query_tokens | cached_tokens)

    if not query_tokens or not cached_tokens or not union:
        return False, 0.0

    jaccard = intersection / union
    query_overlap = intersection / len(query_tokens)
    cached_overlap = intersection / len(cached_tokens)
    bidirectional_overlap = min(query_overlap, cached_overlap)
    score = _question_text_score(query_text, cached_question)

    shortest_len = min(len(query_tokens), len(cached_tokens))
    required_jaccard = (
        SHORT_QUERY_MIN_TOKEN_JACCARD
        if shortest_len <= SHORT_QUERY_TOKEN_LIMIT
        else MIN_TOKEN_JACCARD
    )

    return (
        score >= TEXT_THRESHOLD
        and jaccard >= required_jaccard
        and bidirectional_overlap >= MIN_BIDIRECTIONAL_OVERLAP
    ), score

def get_semantic_collection(collection_name):
    return 'semantic_' + collection_name

def set_semantic_cache(client, collection_name, question, answer):
    """
    Lưu kết quả mới vào Semantic Cache dưới dạng Hybrid Vector.
    Hàm này tự động sinh embedding (Cả Dense và Sparse) từ câu hỏi đầu vào.
    """
    # 1. Trích xuất cả dense và sparse embedding từ câu hỏi
    vectors = get_vector_embedding(question)
    
    # 2. Xử lý làm phẳng và chuẩn hóa cấu trúc dữ liệu cho Qdrant Hybrid
    dense_vector = vectors['dense'][0] if isinstance(vectors['dense'], list) and isinstance(vectors['dense'][0], list) else vectors['dense']
    sparse_vector = vectors['sparse'][0] if isinstance(vectors['sparse'], list) else vectors['sparse']
    
    # 3. Chuẩn bị cấu trúc Named Vectors cho cơ chế Hybrid của Qdrant
    hybrid_vector = {
        "dense": list(map(float, dense_vector)),
        "sparse": models.SparseVector(
            indices=list(sparse_vector.indices),
            values=list(map(float, sparse_vector.values))
        )
    }

    # 4. Đẩy dữ liệu vào Qdrant qua lệnh upsert chuẩn Hybrid
    try:
        client.upsert(
            collection_name=collection_name,
            points=[
                models.PointStruct(
                    id=str(uuid.uuid4()),
                    vector=hybrid_vector,
                    payload={
                        "question": question,
                        "answer": answer
                    }
                )
            ]
        )
    except:
        # Tự động tạo lại index chuẩn hybrid nếu gặp lỗi cấu hình vector
        vo.create_index(client, collection_name, has_sparse=True)
        client.upsert(
            collection_name=collection_name,
            points=[
                models.PointStruct(
                    id=str(uuid.uuid4()),
                    vector=hybrid_vector,
                    payload={
                        "question": question,
                        "answer": answer
                    }
                )
            ]
        )   
         
    print(f"[+] Đã lưu câu hỏi vào Hybrid Semantic Cache thành công.")

def get_semantic_cache(client, collection_name, query_vectors, query_text=None, threshold=THRESHOLD):
    """
    Kiểm tra xem câu hỏi tương tự đã có trong cache chưa.

    Lưu ý: không dùng RRF score để quyết định cache hit vì RRF là điểm xếp hạng
    tương đối, không phải cosine similarity. Khi cache chỉ có một vài điểm, điểm
    đầu tiên có thể luôn đứng hạng 1 và làm trả nhầm câu trả lời cũ.
    query_vectors: Dictionary chứa cả 'dense' và 'sparse'
    """
    # 1. Chuẩn hóa dữ liệu Dense Vector về mảng phẳng 1D
    dense_data = query_vectors['dense']
    if isinstance(dense_data, list) and len(dense_data) > 0 and isinstance(dense_data[0], list):
        dense_query = list(map(float, dense_data[0]))
    else:
        dense_query = list(map(float, dense_data))

    # 2. Dùng dense cosine score thật cho semantic cache. Hybrid RRF chỉ phù hợp
    # cho retrieval/ranking, không phù hợp làm ngưỡng cache hit tuyệt đối.
    try:
        search_result = client.query_points(
            collection_name=collection_name,
            query=dense_query,
            using='dense',
            limit=CACHE_SEARCH_LIMIT,
            with_payload=True
        )
        
        # 3. Kiểm tra kết quả trả về từ đối tượng QueryResponse
        points = search_result.points if hasattr(search_result, 'points') else search_result
        
        for best_match in points or []:
            cached_question = best_match.payload.get("question", "")
            text_match, text_score = (
                _question_text_match(query_text, cached_question)
                if query_text
                else (True, 1.0)
            )
            
            print(f"[*] Phân tích Cache - Best Match Dense Cosine Score: {best_match.score:.4f}")
            print(f"[*] Cache candidate question: {cached_question[:120]}")
            print(f"[*] Cache question text score: {text_score:.4f}")
            
            if best_match.score >= threshold and text_match:
                print(f"[*] Semantic Cache Hit! (Score: {best_match.score:.4f})")
                return best_match.payload.get("answer")

        print(
            f"[*] Semantic Cache Miss. No candidate passed "
            f"dense>={threshold:.4f} and text>={TEXT_THRESHOLD:.4f}"
        )
                
    except Exception as e:
        error_msg = str(e)
        # Nếu dính lỗi cấu hình sai hoặc thiếu tên vector "dense"
        if "Not existing vector name error: dense" in error_msg or "400" in error_msg:
            print(f"[!] Phát hiện collection cache '{collection_name}' cấu hình sai hoặc chưa tồn tại.")
            print(f"[*] Đang tự động sửa cấu trúc bằng vo.create_index...")
            try:
                # Gọi hàm của bạn để dựng lại collection chuẩn Hybrid
                vo.create_index(client, collection_name, has_sparse=True)
                print(f"[+] Sửa cấu trúc collection '{collection_name}' thành công.")
            except Exception as create_err:
                print(f"[-] Lỗi khi cố gắng tự động sửa collection: {create_err}")
            
            # Vì collection vừa tạo lại/sửa lại chắc chắn đang trống, nên mặc định là Cache Miss
            print(f"[*] Trạng thái: Cache Miss (Bộ chứa rỗng). Đang chuyển tiếp câu hỏi tới LLM...")
            return None
        else:
            # Nếu dính các lỗi hệ thống khác thì ném ra ngoài để theo dõi
            print(f"[-] Lỗi hệ thống không xác định tại Cache: {error_msg}")
            raise e
            
    return None
