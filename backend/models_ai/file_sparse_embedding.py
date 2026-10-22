import os

from fastembed import SparseTextEmbedding

# Sử dụng BM25 để tạo Sparse Vector cho Hybrid Search
# Lưu ý: IDF do Qdrant tính (SparseVectorParams(modifier=IDF)), model chỉ sinh trọng số TF
SPARSE_MODEL_NAME = "Qdrant/bm25"
BATCH_SIZE = 50
CACHE_DIR = os.getenv("FASTEMBED_CACHE_DIR", os.path.join(os.path.dirname(__file__), "../cache"))
os.makedirs(CACHE_DIR, exist_ok=True)

# Khởi tạo model (chỉ chạy một lần khi import)
try:
    sparse_model = SparseTextEmbedding(model_name=SPARSE_MODEL_NAME, cache_dir=CACHE_DIR)
    print(f"[*] Sparse Model ({SPARSE_MODEL_NAME}) khởi tạo thành công")
except Exception as e:
    import logging
    logger = logging.getLogger(__name__)
    logger.error(f"Lỗi khởi tạo Sparse Model: {e}", exc_info=True)
    sparse_model = None

def embed_sparse_chunks(input_data, batch_size = BATCH_SIZE):
    """
    input_data: Một chuỗi (câu hỏi) hoặc danh sách các chuỗi (chunks).
    Trả về: Danh sách các đối tượng SparseVector (indices và values).
    """
    # Nếu input_data là string đơn lẻ, đưa nó vào list
    if isinstance(input_data, str):
        input_data = [input_data]
    
    if sparse_model is None:
        print("[!] Mô hình Sparse chưa được khởi tạo thành công.")
        return []

    try:
        all_sparse_embeddings = []
        
        # Xử lý theo lô (batch processing) tương tự file Dense Embedding
        for i in range(0, len(input_data), batch_size):
            batch = input_data[i : min(i + batch_size, len(input_data))]
            print(f"[*] Sparse embedding batch {i // batch_size + 1}: {len(batch)} items")
            
            # fastembed trả về một generator, ta chuyển nó thành list
            # Mỗi kết quả là một đối tượng có thuộc tính .indices và .values
            embeddings_generator = sparse_model.embed(batch)
            batch_embeddings = list(embeddings_generator)
            all_sparse_embeddings.extend(batch_embeddings)
            print(f"[*] Sparse embedding batch completed: {len(batch_embeddings)} vectors")
            
        print(f"[*] Sparse embedding completed: {len(all_sparse_embeddings)} total vectors")
        return all_sparse_embeddings
    
    except Exception as e:
        import traceback
        print(f"[!] Lỗi khi thực hiện Sparse Embedding: {e}")
        traceback.print_exc()
        return []


def embed_sparse_query(query):
    """
    Sparse embedding cho câu hỏi. BM25 dùng query_embed (mỗi token trọng số 1),
    khác với embed() dành cho tài liệu (trọng số TF đã chuẩn hoá theo độ dài).
    """
    if sparse_model is None:
        print("[!] Mô hình Sparse chưa được khởi tạo thành công.")
        return []

    try:
        return list(sparse_model.query_embed(query))
    except Exception as e:
        import traceback
        print(f"[!] Lỗi khi thực hiện Sparse Embedding cho câu hỏi: {e}")
        traceback.print_exc()
        return []
