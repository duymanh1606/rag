import hashlib
import logging

from src.core.redis_client import get_redis

logger = logging.getLogger(__name__)

# TTL mặc định: 1 giờ
DEFAULT_TTL = 3600

# Prefix key để tránh conflict với các key Redis khác
_PREFIX = "rag:exact:"


def _make_key(question: str) -> str:
    digest = hashlib.md5(question.strip().lower().encode()).hexdigest()
    return f"{_PREFIX}{digest}"


# Exact cache (Layer 1 - Redis)

def get_exact_cache(question: str) -> str | None:
    """Lấy answer từ Redis nếu câu hỏi đã được cache chính xác."""
    try:
        r = get_redis()
        value = r.get(_make_key(question))
        if value:
            logger.info(f"[Cache] L1 hit: {question[:60]}")
            return value
    except Exception as e:
        logger.warning(f"[Cache] Redis get error: {e}")
    return None


def set_exact_cache(question: str, answer: str, ttl: int = DEFAULT_TTL) -> None:
    """Lưu answer vào Redis với TTL."""
    try:
        r = get_redis()
        r.setex(_make_key(question), ttl, answer)
        logger.info(f"[Cache] L1 set (ttl={ttl}s): {question[:60]}")
    except Exception as e:
        logger.warning(f"[Cache] Redis set error: {e}")


def delete_exact_cache(question: str) -> None:
    """Xóa cache của một câu hỏi cụ thể."""
    try:
        get_redis().delete(_make_key(question))
    except Exception as e:
        logger.warning(f"[Cache] Redis delete error: {e}")


# Cache invalidation

def invalidate_all_exact_cache() -> int:
    """
    Xóa toàn bộ exact cache. Gọi khi upload hoặc xóa document.
    Trả về số key đã xóa.
    """
    try:
        r = get_redis()
        keys = r.keys(f"{_PREFIX}*")
        if keys:
            deleted = r.delete(*keys)
            logger.info(f"[Cache] Invalidated {deleted} exact cache keys")
            return deleted
    except Exception as e:
        logger.warning(f"[Cache] Redis invalidate error: {e}")
    return 0
