from qdrant_client import QdrantClient
from qdrant_client.http import models
import uuid
import logging

VECTOR_SIZE = 768
VECTOR_SEARCH_LIMIT = 10
VECTOR_DB_FILEPATH = './data/qdrant_db'

logger = logging.getLogger(__name__)

def init_client(db_path = VECTOR_DB_FILEPATH):
    return QdrantClient(path = db_path)

def create_index(client, collection_name, has_sparse, vector_size = VECTOR_SIZE, recreate=False):
    """Create collection only when missing. Never delete existing vectors here."""
    if client.collection_exists(collection_name):
        print(f"[*] Collection '{collection_name}' already exists")
        if not recreate:
            return
        else:
            client.delete_collection(collection_name)
            print(f"[*] Recreate collection '{collection_name}'")

    if has_sparse:
        # Giữ nguyên Named Vectors cho tài liệu RAG chính (cần phân biệt dense/sparse)
        client.create_collection(
            collection_name=collection_name,
            vectors_config={
                'dense': models.VectorParams(
                    size=vector_size,
                    distance=models.Distance.COSINE
                )
            },
            sparse_vectors_config={
                'sparse': models.SparseVectorParams(modifier=models.Modifier.IDF)
            }
        )
        print(f"[*] Created collection with sparse vector: {collection_name}")
    else:
        # SỬA Ở ĐÂY: Dành cho Semantic Cache - truyền trực tiếp VectorParams, KHÔNG bọc trong dict
        client.create_collection(
            collection_name=collection_name,
            vectors_config=models.VectorParams(
                size=vector_size,
                distance=models.Distance.COSINE
            )
        )
        print(f"[*] Created collection with no sparse vector (Unnamed Default Vector): {collection_name}")


def delete_points_by_doc_uuid(client, collection_name, doc_uuid):
    if not doc_uuid or not client.collection_exists(collection_name):
        return

    client.delete(
        collection_name=collection_name,
        points_selector=models.FilterSelector(
            filter=models.Filter(
                must=[
                    models.FieldCondition(
                        key="doc_uuid",
                        match=models.MatchValue(value=doc_uuid),
                    )
                ]
            )
        ),
    )


def add_vectors(client, collection_name, dense_vectors, sparse_vectors, chunks, metadata_list = None):
    """
    vectors: List các embeddings
    chunks: List các đoạn văn bản
    metadata_list: List các dict chứa {'page': ..., 'source': ...}
    """
    points = []
    for i in range(len(dense_vectors)):
        # Khởi tạo payload với nội dung text
        payload = {"text": chunks[i]}
        
        # Nếu có metadata (số trang, tên file), gộp chung vào payload
        if metadata_list and i < len(metadata_list):
            payload.update(metadata_list[i])

        # Tạo sparse vector theo đúng định dạng Qdrant
        try:
            sparse_indices = sparse_vectors[i].indices.tolist()
            sparse_values = sparse_vectors[i].values.tolist()
        except (AttributeError, TypeError) as e:
            print(f"[!] Lỗi khi chuyển đổi sparse vector: {e}")
            sparse_indices = []
            sparse_values = []
        
        sparse_val = models.SparseVector(
            indices=sparse_indices,
            values=sparse_values
        )

        points.append(
            models.PointStruct(
                # Dùng UUID để tránh việc nạp file mới ghi đè file cũ
                id=str(uuid.uuid4()), 
                # id = i,
                vector= {
                    'dense': dense_vectors[i],
                    'sparse': sparse_val
                },
                payload=payload
            )
        )
    
    client.upsert(
        collection_name=collection_name,
        points=points
    )
    print(f"📥 Đã nạp thành công {len(points)} vectors vào '{collection_name}'")

def search_vectors(client, collection_name, query_vector: dict, limit=VECTOR_SEARCH_LIMIT):
    """Tìm kiếm Hybrid sử dụng RRF Fusion"""

    # --- XỬ LÝ DENSE VECTOR ---
    dense_query = query_vector.get('dense')
    # Nếu Ollama trả về list lồng [[...]], ta lấy phần tử đầu tiên
    if isinstance(dense_query, list) and len(dense_query) > 0 and isinstance(dense_query[0], list):
        dense_query = dense_query[0]

    # --- XỬ LÝ SPARSE VECTOR ---
    sparse_query = query_vector.get('sparse')
    if not sparse_query:
        search_result = client.query_points(
            collection_name=collection_name,
            query=dense_query,
            using='dense',
            limit=limit
        )
        return [
            {
                "text": hit.payload.get("text", ""),
                "score": hit.score,
                "metadata": hit.payload
            }
            for hit in search_result.points
        ]
    
    # Nếu sparse_data là list (kết quả từ embed_sparse_chunks), ta lấy phần tử đầu tiên
    if isinstance(sparse_query, list) and len(sparse_query) > 0:
        sparse_query = sparse_query[0]
    
    # Ép kiểu dữ liệu về dictionary mà Qdrant chấp nhận (indices và values phải là list)
    # Chúng ta sử dụng .tolist() nếu chúng là mảng numpy
    sparse_query = models.SparseVector(
        indices=sparse_query.indices.tolist() if hasattr(sparse_query.indices, 'tolist') else sparse_query.indices,
        values=sparse_query.values.tolist() if hasattr(sparse_query.values, 'tolist') else sparse_query.values
    )

    # --- THỰC HIỆN TRUY VẤN LAI ---
    search_result = client.query_points(
        collection_name=collection_name,
        prefetch=[
            models.Prefetch(
                query=dense_query,
                using='dense',
                limit=limit
            ),
            models.Prefetch(
                query=sparse_query,
                using='sparse',
                limit=limit
            ),
        ],
        # Gộp kết quả từ 2 phương pháp tìm kiếm
        query=models.FusionQuery(fusion=models.Fusion.RRF),
        limit=limit
    )
    
    # Trích xuất kết quả
    results = []
    for hit in search_result.points:
        results.append({
            "text": hit.payload.get("text", ""),
            "score": hit.score,
            "metadata": hit.payload
        })
    return results

from qdrant_client.http import models

def get_extended_results(client, collection_name, search_results, window_size=2):
    """
    Kéo dài ngữ cảnh cho mỗi kết quả tìm kiếm bằng cách lấy thêm các chunk liền sau.
    Trả về định dạng: {'text': '...', 'score': 0, 'metadata': {...}}
    """
    if not search_results:
        return []

    extended_results = []

    for res in search_results:
        meta = res.get('metadata', {})
        source_name = meta.get('source_name')
        current_idx = meta.get('block_index')

        # Nếu không có thông tin index hoặc nguồn, giữ nguyên kết quả cũ
        if current_idx is None or not source_name:
            extended_results.append(res)
            continue

        # Truy vấn Qdrant để lấy các block tiếp theo (idx + 1 đến idx + window_size)
        # Sử dụng scroll với Filter để truy xuất chính xác, không dùng vector search ở đây
        additional_points, _ = client.scroll(
            collection_name=collection_name,
            scroll_filter=models.Filter(
                must=[
                    models.FieldCondition(key="source_name", match=models.MatchValue(value=source_name)),
                    models.FieldCondition(
                        key="block_index", 
                        range=models.Range(gt=current_idx, lte=current_idx + window_size)
                    )
                ]
            ),
            limit=window_size,
            with_payload=True
        )

        # Sắp xếp các điểm lấy thêm theo thứ tự block_index tăng dần
        additional_points.sort(key=lambda x: x.payload.get('block_index', 0))

        # Gộp nội dung: Text gốc + các đoạn liền kề
        full_text = res['text']
        for p in additional_points:
            p_text = p.payload.get('text', '').strip()
            if p_text:
                full_text += "\n" + p_text

        # Tạo object kết quả mới theo đúng format bạn yêu cầu
        extended_results.append({
            "text": full_text,
            "score": res.get('score', 0), # Giữ nguyên score từ vector search gốc
            "metadata": meta  # Giữ nguyên metadata của chunk mấu chốt để dẫn nguồn
        })

    return extended_results
