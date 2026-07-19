from pypdf import PdfReader
from models_ai.base_parser import BaseParser
import logging

# Vô hiệu hóa các thông báo cảnh báo từ thư viện pypdf
logging.getLogger("pypdf").setLevel(logging.ERROR)

class PDFParser(BaseParser):
    def can_parse(self, source: dict) -> bool:
        if isinstance(source, str):
            return source.lower().endswith('.pdf')
        if isinstance(source, dict):
           return source.get('content_type') =='pdf'
        return False
    
    def parse(self, source: dict) -> list[dict]:
        reader = PdfReader(source["path"])
        units = []
        for i, page in enumerate(reader.pages):
            # Trong một số phiên bản pypdf, `extract_text` là method, một số là property.
            # Gọi một cách an toàn: nếu là callable -> gọi, nếu không -> lấy giá trị, nếu lỗi -> rỗng.
            try:
                extractor = getattr(page, "extract_text", None)
                if callable(extractor):
                    text = extractor() or ""
                else:
                    text = extractor or ""
            except Exception:
                text = ""

            units.append({
                "source_type": "file",
                "content_type": "pdf",
                "source_name": source["source_name"],
                "page_num": i+1,
                "section_title": None,
                "text": text,
            })
        return units