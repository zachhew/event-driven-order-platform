from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from redis.asyncio import Redis

from order_platform.core.settings import get_settings


class RedisCache:
    def __init__(self, redis: Redis[Any]) -> None:
        self._redis = redis

    @classmethod
    def from_settings(cls) -> RedisCache:
        settings = get_settings()
        redis = Redis.from_url(settings.redis_url, decode_responses=True)
        return cls(redis)

    async def get_json(self, key: str) -> dict[str, Any] | None:
        value = await self._redis.get(key)
        if value is None:
            return None
        data = json.loads(value)
        if not isinstance(data, dict):
            msg = f"Redis key {key} did not contain a JSON object"
            raise ValueError(msg)
        return data

    async def set_json(self, key: str, value: Mapping[str, Any], ttl_seconds: int) -> None:
        await self._redis.set(key, json.dumps(value, default=str), ex=ttl_seconds)

    async def delete(self, *keys: str) -> None:
        if keys:
            await self._redis.delete(*keys)

    async def hgetall(self, key: str) -> dict[str, str]:
        return await self._redis.hgetall(key)

    async def hincrby(self, key: str, field: str, amount: int) -> None:
        await self._redis.hincrby(key, field, amount)

    async def expire(self, key: str, ttl_seconds: int) -> None:
        await self._redis.expire(key, ttl_seconds)

    async def set_once(self, key: str, value: str, ttl_seconds: int) -> bool:
        return bool(await self._redis.set(key, value, ex=ttl_seconds, nx=True))

    async def close(self) -> None:
        await self._redis.close()
