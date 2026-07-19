from models_ai.pdf_parser import PDFParser
from models_ai.web_parser import WebParser
from models_ai.text_parser import TextParser
from models_ai.docx_parser import DocxParser
class ParserRegistry:
    def __init__(self):
        self.parsers = [
            PDFParser(),
            WebParser(),
            TextParser(),
            DocxParser(),
        ]
    def get_parser(self, source: dict):
        for parser in self.parsers:
            if parser.can_parse(source):
                return parser
        raise ValueError(
            f"No parser found for source_type={source.get('source_type')}, "
            f"content_type={source.get('content_type')}"
        )