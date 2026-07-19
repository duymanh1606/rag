import ollama
import re
import os
from models_ai.create_prompt import build_prompt

# Sử dụng Ollama Local (miễn phí, chạy offline)
# Đảm bảo đã chạy: ollama pull llama3
MODEL_OLLAMA = os.getenv("OLLAMA_MODEL", "llama3")

def generate_answer_with_citations(search_results, query, mode, model_name=MODEL_OLLAMA):
    """
    Hàm nhận vào danh sách kết quả từ Qdrant (sau Rerank), 
    gọi Ollama Local để trả lời dạng Streaming kèm trích dẫn nguồn.
    """
    if not search_results:
        return "Hệ thống không tìm thấy thông tin về vấn đề bạn hỏi trong tài liệu.\n"

    # 1. Chuẩn bị ngữ cảnh (Context) và bản đồ nguồn (Source Map)
    context_parts = []
    source_map = {}
    
    for i, res in enumerate(search_results):
        source_id = i + 1
        source_map[source_id] = res.get('metadata', {})
        
        text_clean = res.get('text', '').strip()
        context_parts.append(f"Tài liệu [{source_id}]: {text_clean}")
    
    full_context = "\n\n".join(context_parts)

    # 2. Xây dựng Prompt hệ thống và cấu trúc tin nhắn cho Ollama
    # Nhúng điều kiện Guardrail trực tiếp vào đây để thay thế check_answerability cũ
    system_prompt = build_prompt(full_context, query)
    
    user_prompt = f"NGỮ CẢNH:\n{full_context}\n\nCÂU HỎI THỰC TẾ: {query}"

    # 3. Gọi Ollama Local với chế độ STREAM
    print(f"\n🔍 Đang gọi Ollama Local ({model_name})...")
    print("🤖 AI TRẢ LỜI: ", end="", flush=True)
    
    full_answer = ""
    
    try:
        response_stream = ollama.chat(
            model=model_name,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            stream=True,
            options={
                "temperature": 0.2,   # Thấp để tối ưu khả năng bám sát tài liệu
                "num_predict": 1000   # Tương đương max_tokens
            }
        )
        
        for chunk in response_stream:
            # Lấy content từ chunk stream theo cấu trúc Ollama
            content = chunk['message']['content']
            if content:
                print(content, end="", flush=True)
                full_answer += content
                
    except Exception as e:
        print(f"\n[Lỗi kết nối Ollama]: {e}")
        return "Có lỗi xảy ra khi kết nối với Ollama. Hãy kiểm tra Ollama đang chạy (ollama serve)."
    
    print("\n" + "="*50)


    # 5. Trích xuất các nguồn thực tế được AI sử dụng dựa trên câu trả lời
    used_source_ids = re.findall(r"\[(\d+)\]", full_answer)
    unique_source_ids = sorted(list(set(map(int, used_source_ids))))

    # 6. Định dạng phần Tài liệu tham khảo ở cuối
    citation_output = "--- TÀI LIỆU THAM KHẢO ---\n"
    
    if not unique_source_ids:
        citation_output += "Không có trích dẫn cụ thể được tìm thấy (AI không gắn nhãn nguồn)."
    else:
        for sid in unique_source_ids:
            meta = source_map.get(sid)
            if meta:
                file_name = meta.get("source_name") or meta.get("source") or "Không rõ nguồn"
                page = meta.get("page_num") or meta.get("page") or "?"
                citation_output += f"[{sid}] Tên file: {file_name} - Trang: {page}\n"
            else:
                citation_output += f"[{sid}] Nguồn không xác định trong hệ thống.\n"
    
    return full_answer + "\n\n" + citation_output