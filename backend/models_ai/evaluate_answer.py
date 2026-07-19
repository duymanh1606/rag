import re
import numpy as np
from models_ai.get_embedding import get_vector_embedding

# Danh sách các cụm từ khóa "từ chối" điển hình trong tiếng Việt và tiếng Anh
UNINFORMATIVE_KEYWORDS = [
    r"không (tìm thấy|thấy|có|cung cấp|đề cập|biết) thông tin",
    r"xin lỗi, tôi không",
    r"tài liệu không (nói|nhắc|đề cập)",
    r"không thể trả lời",
    r"chưa có thông tin",
    r"i (don't|do not) know",
    r"i cannot find",
    r"information not found",
    r"no information available"
]

# Các câu mẫu đại diện cho việc "không có thông tin" để so sánh vector
SEMANTIC_REFUSAL_EXAMPLES = [
    "Xin lỗi, tôi không tìm thấy thông tin liên quan trong tài liệu.",
    "Rất tiếc, thông tin bạn yêu cầu không được đề cập.",
    "Tôi không biết câu trả lời cho câu hỏi này dựa trên ngữ cảnh dữ liệu.",
    "Hiện tại hệ thống chưa cập nhật dữ liệu về vấn đề này."
]

def _cosine_similarity(v1, v2):
    """Hàm bổ trợ tính khoảng cách Cosine giữa 2 vector phẳng"""
    dot_product = np.dot(v1, v2)
    norm_v1 = np.linalg.norm(v1)
    norm_v2 = np.linalg.norm(v2)
    if norm_v1 == 0 or norm_v2 == 0:
        return 0.0
    return float(dot_product / (norm_v1 * norm_v2))

def is_bad_answer(answer_text: str, semantic_threshold: float = 0.85) -> bool:
    """
    Nhận diện câu trả lời không cung cấp thông tin/từ chối từ LLM.
    Trả về True nếu câu trả lời là 'vô nghĩa/không có thông tin'.
    """
    if not answer_text or not answer_text.strip():
        return True
        
    cleaned_text = answer_text.strip().lower()

    # --- TẦNG 1: RULE-BASED (Kiểm tra từ khóa/Regex) ---
    for pattern in UNINFORMATIVE_KEYWORDS:
        if re.search(pattern, cleaned_text):
            print(f"[*] Phát hiện từ chối qua Rule-based (Pattern: {pattern})")
            return True

    # --- TẦNG 2: SEMANTIC-BASED (Kiểm tra ngữ nghĩa qua Embedding) ---
    try:
        # 1. Lấy Dense Embedding của câu trả lời cần kiểm tra
        target_vectors = get_vector_embedding(answer_text)
        # Làm phẳng vector về mảng 1D
        target_dense = target_vectors['dense'][0] if isinstance(target_vectors['dense'], list) and isinstance(target_vectors['dense'][0], list) else target_vectors['dense']
        target_dense = np.array(target_dense)

        # 2. So sánh với các câu từ chối mẫu
        for example in SEMANTIC_REFUSAL_EXAMPLES:
            example_vectors = get_vector_embedding(example)
            example_dense = example_vectors['dense'][0] if isinstance(example_vectors['dense'], list) and isinstance(example_vectors['dense'][0], list) else example_vectors['dense']
            example_dense = np.array(example_dense)
            
            similarity = _cosine_similarity(target_dense, example_dense)
            
            # Nếu độ tương đồng vượt ngưỡng, coi như câu này đồng nghĩa với câu từ chối
            if similarity >= semantic_threshold:
                print(f"[*] Phát hiện từ chối qua Ngữ nghĩa (Độ tương đồng: {similarity:.4f} với mẫu: '{example}')")
                return True
                
    except Exception as e:
        print(f"[-] Lỗi xử lý kiểm tra ngữ nghĩa: {e}")
        # Nếu lỗi embedding, hệ thống vẫn an toàn dựa vào tầng Rule-based phía trên

    return False