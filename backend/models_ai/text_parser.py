from models_ai.base_parser import BaseParser
class TextParser(BaseParser):
    def can_parse(self, source) -> bool:
            # Nếu là string, kiểm tra đuôi file
            if isinstance(source, str):
                return source.lower().endswith('.txt')
            # Nếu là dict, kiểm tra content_type
            if isinstance(source, dict):
                return source.get("content_type") in ["txt", "text", "plain_text"]
            return False
    
    def parse(self, source: dict) -> list[dict]:
        text = source .get("text")
        if text is None and source.get("path"):
            with open(source["path"], "r", encoding = "utf-8") as f:
                text = f.read()
        return [{
            "source_type": source.get("source_type", "text"),
            "content_type": "plain_text",
            "source_name": source.get("source_name", "manual_text"),
            "page_num": 1,
            "block_index": 1,
            "section_title": None,
            "text": text or "",
        }]
                