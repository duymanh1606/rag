from models_ai.universal_parser import UniversalParser
from qdrant_client import QdrantClient
# Lưu ý: Đảm bảo trong File_chunking.py hàm chunk_text nhận vào List[Dict]
from models_ai.file_chunking import chunk_text 
from models_ai.file_embedding import embed_chunks
from models_ai.file_sparse_embedding import embed_sparse_chunks
from models_ai.source_detector import detect_source
import backend.models_ai.vector_operators as vo 
from models_ai.generate_answer import generate_answer_with_citations
from models_ai.get_embedding import get_vector_embedding
from models_ai.vector_ranker import rerank_results
from models_ai.results_filter import results_filter
from models_ai.pipelines import generate_answer
from models_ai.semantic_cache import get_semantic_collection
import os
from evaluate_answer import is_bad_answer

# Đường dẫn file test cụ thể
# file_path_1 = r".\data\raw\CS AI - Nguyen Trung Kien.docx"
# file_path_2 = r".\data\raw\CS AI - Vo Van Hau.docx"
file_path = r".\data\raw\TMQT.pdf"

def main():
    # --- BƯỚC 1: XỬ LÝ DỮ LIỆU ĐẦU VÀO ---
    # print("1. Đang trích xuất văn bản theo trang...")

    # parser = UniversalParser()
    
    # # # parser.parse trả về List[Dict] ví dụ: [{"text": "...", "page_num": 1, "source_name": "..."}]
    # # # pages_data1 = parser.parse(detect_source(file_path_1))
    # # # pages_data2 = parser.parse(detect_source(file_path_2))
    # pages_data = parser.parse(detect_source(file_path))

    # print("2. Đang chia nhỏ văn bản và gán metadata trang...")
    # # # chunk_text bây giờ xử lý danh sách các trang và trả về (list_chunks, list_metadata)
    # # # chunks1, metadata_list1 = chunk_text(pages_data1)
    # # # chunks2, metadata_list2 = chunk_text(pages_data2)
    # chunks, metadata_list = chunk_text(pages_data)

    # # # --- BƯỚC 2: VECTOR HÓA ---
    # print(f"3. Đang tạo vector cho {len(chunks)} đoạn văn từ File ...")
    # dense_vectors = embed_chunks(chunks)
    # sparse_vectors =embed_sparse_chunks(chunks)

    # # # print(f"3. Đang tạo vector cho {len(chunks2)} đoạn văn từ File 2...")
    # # # vectors2 = embed_chunks(chunks2)

    # # # # # --- BƯỚC 3: LƯU TRỮ ---
    # qdrant_client = QdrantClient(
    #     host=os.getenv("QDRANT_HOST", "qdrant"),
    #     port=int(os.getenv("QDRANT_PORT", "6333")),
    # )

    # collection_name = 'pdf_documents'
    # message = 'Newton method là gì'

    answer = """Dựa trên tài liệu được cung cấp, LDA (Linear Discriminant Analysis - Phân tích biệt thức tuyến tính) là một thuật toán học có giám sát [2].

Ý tưởng cơ bản của LDA là tìm một không gian mới với số chiều nhỏ hơn không gian ban đầu sao cho hình chiếu của các điểm trong cùng lớp trong không gian mới gần nhau, trong khi hình chiếu của các điểm thuộc các lớp khác nhau xa nhau [2].

LDA hoạt động rất tốt nếu các lớp là tách biệt tuyến tính, nhưng chất lượng mô hình giảm đi rõ rệt nếu các lớp không tách biệt tuyến tính [2]. Với bài toán có C lớp, số chiều của không gian mới không được vượt quá C−1 [2][11].

LDA là thuật toán đi tìm giá trị lớn nhất của hàm mục tiêu để thu được phương sai liên lớp lớn và phương sai nội lớp nhỏ [4]. Nghiệm của bài toán tối ưu LDA là nghiệm của phương trình đạo hàm hàm mục tiêu bằng không [5].

--- TÀI LIỆU THAM KHẢO --- [2] Tên file: book_ML.pdf - Trang: 299 [4] Tên file: book_ML.pdf - Trang: 292 [5] Tên file: book_ML.pdf - Trang: 293 [11] Tên file: book_ML.pdf - Trang: 297"""


    print(is_bad_answer(answer))
    # # # # Tạo index (Chỉ cần tạo 1 lần)
    # vo.create_index(client, get_semantic_collection(collection_name), False)
    
    # return
    # # Nạp dữ liệu của cả 2 file vào cùng một collection
    # print("4. Đang nạp dữ liệu vào Qdrant...")
    # # # # vo.add_vectors(client, collection_name, vectors1, chunks1, metadata_list1)
    # # # # vo.add_vectors(client, collection_name, vectors2, chunks2, metadata_list2)

    # vo.add_vectors(client, collection_name, dense_vectors, sparse_vectors, chunks, metadata_list)

    # # --- BƯỚC 4: KIỂM TRA TÌM KIẾM (TRUY VẤN THỬ) ---
    # question = "Newton method là gì"
    # print(f"\n🔍 Đang tìm kiếm thử cho câu hỏi: '{question}'")

    # # Embed câu hỏi
    # embedded_question = embed_chunks(question)
    # if not embedded_question:
    #     print("❌ Lỗi: Không thể tạo embedding cho câu hỏi.")
    #     return
        
    # # answer = generate_answer(client, collection_name, question, 'local')
    # answer = generate_answer(qdrant_client, collection_name, message, 'local')

    # print(answer)

    # qdrant_client.close()

    # print(detect_source(file_path))

if __name__ == "__main__":
    main()