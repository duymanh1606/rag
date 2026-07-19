#interface chung cho mọi parser
from abc import ABC, abstractmethod
from typing import Any
class BaseParser(ABC):
    @abstractmethod
    def can_parse(self, source: dict) -> bool:
        pass
    @abstractmethod
    def parse(self, source: dict) -> list[dict[str, Any]]:
        pass
        