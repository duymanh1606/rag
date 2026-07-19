from models_ai.parser_registry import ParserRegistry
class UniversalParser:
    def __init__(self):
        self.registry = ParserRegistry()
    def parse(self, source: dict) -> list[dict]:
        parser = self.registry.get_parser(source)
        units = parser.parse(source)
        return self._normalize_units(units, source)
    def _normalize_units(self, units: list[dict], source: dict) -> list[dict]:
        # document_id = source["document_id"]
        normalized = []

        for i, unit in enumerate(units):
            normalized.append({
                "content": unit.get("text", ""),
                "metadata" : {
                # "unit_id": f"{document_id}_unit_{i + 1:04d}",
                # "document_id": document_id,
                "source_type": unit.get("source_type", source.get("source_type")),
                "content_type": unit.get("content_type", source.get("content_type")),
                "source_name": unit.get("source_name", source.get("source_name")),
                "page_num": unit.get("page_num"),
                "block_index": unit.get("block_index", i + 1),
                "section_title": unit.get("section_title"),
                }
            })

        return normalized