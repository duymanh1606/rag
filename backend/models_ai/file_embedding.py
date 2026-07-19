import ollama

EMBED_MODEL = 'nomic-embed-text'
BATCH_SIZE = 100

def embed_chunks(input_data, batch_size = BATCH_SIZE):
    """
    input_data: Có thể là một chuỗi văn bản (câu hỏi) hoặc một danh sách các chuỗi (chunks).
    """
    # Nếu input_data là string đơn lẻ, đưa nó vào list để đồng bộ xử lý
    if isinstance(input_data, str):
        input_data = [input_data]
    
    if ollama is None:
        print("Lỗi: package 'ollama' chưa được cài đặt. Cài đặt bằng pip install ollama để dùng embedding.")
        return []

    try:
        # Xử lý theo lô (batch processing) để tránh lỗi timeout/memory với file lớn
        all_embeddings = []
        
        for i in range(0, len(input_data), batch_size):
            batch = input_data[i : min(i + batch_size, len(input_data))]
            print(f"[*] Dense embedding batch {i // batch_size + 1}: {len(batch)} items")
            response = ollama.embed(
                model=EMBED_MODEL,
                input=batch
            )
            embeddings = response.get('embeddings', [])
            all_embeddings.extend(embeddings)
            print(f"[*] Dense embedding batch completed: {len(embeddings)} vectors")
            
        print(f"[*] Dense embedding completed: {len(all_embeddings)} total vectors")
        return all_embeddings
    
    except Exception as e:
        import traceback
        print(f"Lỗi khi thực hiện Embedding: {e}")
        traceback.print_exc()
        return []