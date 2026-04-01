import json
import logging
from typing import Any

import redis.asyncio as aioredis

from app.config import settings

logger = logging.getLogger(__name__)


class RedisClient:
    def __init__(self) -> None:
        self._redis: aioredis.Redis | None = None

    async def connect(self) -> None:
        try:
            self._redis = aioredis.from_url(
                settings.REDIS_URL,
                encoding="utf-8",
                decode_responses=True,
            )
            await self._redis.ping()
        except Exception as exc:
            logger.warning("Redis connection failed: %s", exc)
            self._redis = None

    async def disconnect(self) -> None:
        if self._redis:
            await self._redis.aclose()
            self._redis = None

    async def get_cached(self, key: str) -> Any | None:
        if self._redis is None:
            return None
        try:
            raw = await self._redis.get(key)
            if raw is None:
                return None
            return json.loads(raw)
        except Exception as exc:
            logger.warning("Redis GET error for key %s: %s", key, exc)
            return None

    async def set_cached(self, key: str, value: Any, ttl: int = 3600) -> None:
        if self._redis is None:
            return
        try:
            await self._redis.setex(key, ttl, json.dumps(value, default=str))
        except Exception as exc:
            logger.warning("Redis SET error for key %s: %s", key, exc)

    @staticmethod
    def cache_key(
        pickup_city: str,
        dropoff_city: str,
        car_type: str,
        fuel_type: str,
        date_str: str,
    ) -> str:
        return f"prediction:{pickup_city}:{dropoff_city}:{car_type}:{fuel_type}:{date_str}"


redis_client = RedisClient()
