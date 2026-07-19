import requests
from bs4 import BeautifulSoup
from models_ai.base_parser import BaseParser

class WebParser(BaseParser):
    def can_parse(self, source: dict)->bool:
        if isinstance(source, str):
            return source.lower().startswith('http')
        if isinstance(source, dict):
            return (
                source.get("source_type") == "web"
                or source.get("content_type") == "html"
                or "url" in source
            )
        return False
    
    def parse(self, source: dict) -> list[dict]:
        html = source.get("html")
        if html is None:
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
            }
            response = requests.get(source["url"], headers=headers, timeout=15)
            response.raise_for_status()
            html = response.text
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["script", "style", "nav", "footer"]):
            tag.decompose()
        units = []
        block_index = 1
        current_heading = None
        for tag in soup.find_all(["h1", "h2", "h3", "p", "li"]):
            text = tag.get_text(" ", strip = True)
            if not text:
                continue
            if tag.name in ["h1", "h2", "h3"]:
                current_heading = text
            units.append({
                "source_type" : "web",
                "content_type" : "html",
                "source_name" : source.get("url", source.get("source_name", "web")),
                "page_num": 1,
                "block_index": block_index,
                "section_title": current_heading,
                "text" : text,
                })   
            block_index += 1
        return units