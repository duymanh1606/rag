import os
import logging
import redis

logger = logging.getLogger(__name__)

_pool: redis.ConnectionPool | None = None


def get_redis_pool() -> redis.ConnectionPool:
    global _pool
    if _pool is None:
        redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
        _pool = redis.ConnectionPool.from_url(
            redis_url,
            max_connections=20,
            decode_responses=True,
            socket_connect_timeout=2,
            socket_timeout=2,
        )
        logger.info(f"Redis connection pool created: {redis_url}")
    return _pool


def get_redis() -> redis.Redis:
    return redis.Redis(connection_pool=get_redis_pool())


def ping_redis() -> bool:
    try:
        return get_redis().ping()
    except redis.RedisError as e:
        logger.warning(f"Redis not available: {e}")
        return False
