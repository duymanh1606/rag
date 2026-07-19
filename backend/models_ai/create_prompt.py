# def build_prompt(context_text, query):    
    
#     prompt = f"""
# Dựa vào các đoạn trích dẫn sau đây, hãy trả lời câu hỏi một cách ngắn gọn và chuyên nghiệp. 
# Chỉ sử dụng thông tin được cung cấp. Nếu thông tin không đủ, hãy nói là không tìm thấy.

# --- TRÍCH DẪN ---
# {context_text}

# --- CÂU HỎI ---
# {query}

# TRẢ LỜI (kèm trích dẫn số [n]):
# """
#     return prompt


# def build_prompt(context, query):
#     prompt = f"""
# BẠN LÀ MỘT TRỢ LÝ TRA CỨU TÀI LIỆU. NHIỆM VỤ CỦA BẠN LÀ TRẢ LỜI CÂU HỎI DỰA TRÊN NGỮ CẢNH DƯỚI ĐÂY.

# --- NGỮ CẢNH ---
# {context}
# --- HẾT NGỮ CẢNH ---

# CÂU HỎI: {query}

# QUY TẮC BẮT BUỘC:
# 1. CHỈ sử dụng thông tin từ phần "NGỮ CẢNH" để trả lời. 
# 2. NẾU thông tin trong "NGỮ CẢNH" không chứa câu trả lời cho câu hỏi trên, bạn PHẢI trả lời: "Tôi xin lỗi, tài liệu được cung cấp không chứa thông tin về nội dung này."
# 3. KHÔNG được sử dụng kiến thức bên ngoài của bạn.
# 5. Luôn trích dẫn nguồn bằng số [n] sau mỗi câu.

# VÍ DỤ TRÍCH DẪN NGUỒN ĐÚNG:
# "Inner Join là phép nối dùng để kết hợp các hàng từ nhiều bảng dựa trên điều kiện chung [1]. Ví dụ, ta có thể nối bảng Khách hàng và Đơn hàng qua cột ID [3]."
# TRẢ LỜI:
# """
#     return prompt

# def build_prompt(context, query):
#     prompt = f"""Dựa vào các TÀI LIỆU sau, hãy trả lời câu hỏi.

# {context}

# CÂU HỎI: {query}

# QUY TẮC BẮT BUỘC (PHẢI LÀM THEO):
# Mỗi khi bạn viết xong một ý, bạn PHẢI chèn số thứ tự của tài liệu vào cuối câu đó.
# Ví dụ minh họa: "Inner Join chỉ kết hợp các bản ghi khớp nhau [1]. Trong khi đó, Left Join giữ lại toàn bộ bảng bên trái [2]."

# Bắt đầu viết câu trả lời (NHỚ CHÈN SỐ [n]):"""
#     return prompt

# 

def build_prompt(context, query):
    prompt = f"""Bạn là một chuyên gia phân tích dữ liệu. Hãy trả lời câu hỏi dựa trên tài liệu được cung cấp. Không được để người dùng tự tìm hiểu tài liệu

<TÀI LIỆU>
{context}
</TÀI LIỆU>

CÂU HỎI: {query}

YÊU CẦU BẮT BUỘC:
1. Mọi thông tin trả lời PHẢI được kèm theo trích dẫn dạng [n] ngay sau câu chứa thông tin đó (Ví dụ: "Ý A [1]. Ý B [2]").
2. Nếu thông tin nằm ở nhiều tài liệu, hãy ghi cả hai (Ví dụ: [1][2]).
3. Tuyệt đối không trả lời bằng kiến thức cá nhân. Nếu tài liệu không có, hãy nói "Tôi không tìm thấy thông tin".
4. Giữ lại các ví dụ cụ thể, tên riêng, hoặc con số từ tài liệu để câu trả lời chi tiết hơn.

BẮT ĐẦU TRẢ LỜI:"""
    return prompt