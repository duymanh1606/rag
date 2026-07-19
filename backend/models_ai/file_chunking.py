from langchain_text_splitters import RecursiveCharacterTextSplitter
import re

CHUNK_SIZE = 1000
CHUNK_OVERLAP = 100

# def chunk_text(pages_data, size = CHUNK_SIZE, overlap = CHUNK_OVERLAP):
#     """
#     Xử lý danh sách các trang và trả về các chunks kèm metadata tương ứng.
#     pages_data: List of dicts từ File_reader (mỗi dict có 'content' và 'metadata')
#     """
#     text_splitter = RecursiveCharacterTextSplitter(
#         chunk_size=size,
#         chunk_overlap=overlap,
#         length_function=len,
#         is_separator_regex=False,
#     )

#     all_chunks = []
#     all_metadata = []

#     block_idx = 1
#     for page in pages_data:
#         # Chia nhỏ nội dung của từng trang (đảm bảo page['content'] là string)
#         content = page.get('content') or ""
#         chunks = text_splitter.split_text(content)

#         for chunk in chunks:
#             all_chunks.append(chunk)
#             # Tạo một bản sao metadata để gán block-level info mà không thay đổi nguồn
#             meta = dict(page.get('metadata', {}) or {})
#             # Gắn block_index để có thể tạo point id deterministic
#             meta['block_index'] = meta.get('block_index', block_idx)
#             # Nếu parser cung cấp page_num thì giữ nguyên, nếu không thì không sao
#             all_metadata.append(meta)
#             block_idx += 1

#     return all_chunks, all_metadata

def chunk_text(pages_data, size=1000, overlap=200):
    """
    Gộp toàn bộ văn bản từ các trang lại rồi mới chia nhỏ để đảm bảo Overlap xuyên trang.
    """
    # 1. Nối tất cả các trang kèm dấu mốc (Marker) trang để truy vết metadata
    full_text_list = []
    for page in pages_data:
        p_num = page.get('metadata', {}).get('page_num', 0)
        content = page.get('content') or ""
        # Chèn marker [PAGE:n] vào đầu mỗi nội dung trang
        full_text_list.append(f"\n[PAGE:{p_num}]\n{content}")
    
    full_content = "".join(full_text_list)

    # 2. Cấu hình splitter
    # Separators ưu tiên cắt ở đoạn (\n\n), dòng (\n), rồi mới đến dấu chấm (.)
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=size,
        chunk_overlap=overlap,
        separators=["\n\n", "\n", ".", " ", ""],
        length_function=len
    )

    # 3. Chia nhỏ khối văn bản khổng lồ
    chunks = text_splitter.split_text(full_content)

    all_chunks = []
    all_metadata = []
    
    # Biến theo dõi trang hiện tại (mặc định lấy trang đầu tiên)
    current_page = pages_data[0].get('metadata', {}).get('page_num', 1) if pages_data else 1

    for idx, chunk in enumerate(chunks):
        # Tìm xem trong chunk có dấu mốc trang mới nào không
        # Nếu có [PAGE:3], tức là từ vị trí đó trở đi thuộc trang 3
        page_finds = re.findall(r"\[PAGE:(\d+)\]", chunk)
        if page_finds:
            # Cập nhật trang hiện tại là trang cuối cùng xuất hiện trong chunk
            current_page = int(page_finds[-1])
        
        # Làm sạch chunk: Xóa các dấu mốc [PAGE:n] để AI không bị rối
        clean_text = re.sub(r"\[PAGE:\d+\]", "", chunk).strip()
        
        if len(clean_text) < 10: # Bỏ qua các đoạn quá ngắn hoặc rỗng
            continue

        all_chunks.append(clean_text)
        
        # Gán metadata
        meta = {
            "source_name": pages_data[0].get('metadata', {}).get('source_name', 'Unknown'),
            "page_num": current_page,
            "block_index": idx + 1
        }
        all_metadata.append(meta)

    return all_chunks, all_metadata