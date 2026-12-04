"""Async Redis client and sliding-window rate limiter."""

import logging
import time

from redis.asyncio import Redis

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_redis_client: Redis | None = None


async def init_redis() -> Redis | None:
    """Initialize Redis connection; fail open if Redis is unreachable."""
    global _redis_client
    settings = get_settings()
    try:
        client = Redis.from_url(settings.redis_url, decode_responses=True)
        await client.ping()
        _redis_client = client
        return _redis_client
    except Exception as exc:
        logger.warning("Redis unavailable (%s); rate limiting disabled.", exc)
        _redis_client = None
        return None


async def close_redis() -> None:
    """Close the Redis client on shutdown."""
    global _redis_client
    if _redis_client is not None:
        await _redis_client.aclose()
        _redis_client = None


async def check_redis_health() -> bool:
    """Return True if Redis responds to PING."""
    if _redis_client is None:
        return False
    try:
        return bool(await _redis_client.ping())
    except Exception:
        return False


async def is_rate_limited(client_ip: str) -> bool:
    """Sliding-window rate limit per client IP. Fails open if Redis is down."""
    if _redis_client is None:
        return False
    settings = get_settings()
    key = f"rl:chat:{client_ip}"
    now = time.time()
    window_start = now - settings.rate_limit_window_seconds
    try:
        pipe = _redis_client.pipeline()
        pipe.zremrangebyscore(key, 0, window_start)
        pipe.zadd(key, {str(now): now})
        pipe.zcard(key)
        pipe.expire(key, settings.rate_limit_window_seconds)
        results = await pipe.execute()
        count = int(results[2])
        return count > settings.rate_limit_requests
    except Exception as exc:
        logger.warning("Redis rate-limit check failed (%s); allowing request.", exc)
        return False
