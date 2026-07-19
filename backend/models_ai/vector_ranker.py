from flashrank import Ranker, RerankRequest

# Khởi tạo mô hình bge-reranker-v2-m3 dạng ONNX qua FlashRank
# Lưu ý: Cần viết đúng tên 'bge-reranker-v2-m3' (không có chữ BAAI/) để tránh lỗi 404
ranker = Ranker(model_name='ms-marco-MultiBERT-L-12', cache_dir='cache')

def rerank_results(query, search_results, top_n=5):
    """
    Sử dụng ms-marco-MultiBERT-L-12 của FlashRank để xếp hạng lại kết quả.
    """
    if not search_results:
        return []

    # 1. Chuyển đổi định dạng dữ liệu hiện tại sang chuẩn FlashRank (cần id và text)
    passages = []
    for i, res in enumerate(search_results):
        passages.append({
            "id": i,
            "text": res["text"],
            "metadata": res.get("metadata", {})  # Giữ nguyên metadata gốc (source_name, page_num...)
        })

    # 2. Đóng gói vào Object RerankRequest của FlashRank
    rerank_request = RerankRequest(query=query, passages=passages)
    
    # 3. Thực hiện xếp hạng lại bằng mô hình ONNX M3
    reranked_results = ranker.rerank(rerank_request)

    # 4. Convert ngược lại định dạng gốc {'text', 'score', 'metadata'} 
    # để không làm ảnh hưởng đến hàm sinh câu trả lời (Generate) phía sau
    final_results = []
    for res in reranked_results[:top_n]:
        final_results.append({
            "text": res["text"],
            "score": float(res["score"]),  # Điểm tương quan mới từ FlashRank
            "metadata": res["metadata"]
        })
    
    return final_results