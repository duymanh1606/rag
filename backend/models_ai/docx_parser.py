from pathlib import Path

from docx import Document

from models_ai.base_parser import BaseParser


class DocxParser(BaseParser):
    def can_parse(self, source) -> bool:
        if isinstance(source, str):
            return source.lower().endswith(".docx")
        if isinstance(source, dict):
            path = source.get("path", "")
            return source.get("content_type") in ["docx", "word"] or path.lower().endswith(".docx")
        return False

    def parse(self, source) -> list[dict]:
        file_path = source if isinstance(source, str) else source["path"]
        source_name = source.get("source_name", Path(file_path).name) if isinstance(source, dict) else Path(file_path).name

        doc = Document(file_path)
        units = []
        current_heading = None

        accumulated_text = ""
        accumulated_chars_total = 0
        chars_per_page = 2000
        max_block_size = 500

        texts = []
        for para in doc.paragraphs:
            text = para.text.strip()
            if text:
                texts.append((text, para.style.name if para.style else ""))

        for table in doc.tables:
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if cells:
                    texts.append((" | ".join(cells), ""))

        for text, style_name in texts:
            if style_name.startswith("Heading"):
                current_heading = text

            accumulated_text += text + " "
            accumulated_chars_total += len(text)
            current_page = (accumulated_chars_total // chars_per_page) + 1

            if len(accumulated_text) >= max_block_size:
                units.append(
                    {
                        "source_type": "file",
                        "content_type": "docx",
                        "source_name": source_name,
                        "page_num": current_page,
                        "block_index": len(units) + 1,
                        "section_title": current_heading,
                        "text": accumulated_text.strip(),
                    }
                )
                accumulated_text = ""

        if accumulated_text.strip():
            units.append(
                {
                    "source_type": "file",
                    "content_type": "docx",
                    "source_name": source_name,
                    "page_num": (accumulated_chars_total // chars_per_page) + 1,
                    "block_index": len(units) + 1,
                    "section_title": current_heading,
                    "text": accumulated_text.strip(),
                }
            )

        return units
