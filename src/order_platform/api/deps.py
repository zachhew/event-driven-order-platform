from collections.abc import AsyncIterator
from typing import cast

from fastapi import Request

from order_platform.infrastructure.cache import RedisCache
from order_platform.infrastructure.kafka import KafkaEventPublisher


async def get_cache(request: Request) -> RedisCache:
    return cast(RedisCache, request.app.state.cache)


async def get_publisher(request: Request) -> KafkaEventPublisher:
    return cast(KafkaEventPublisher, request.app.state.publisher)


async def lifespan_cache(request: Request) -> AsyncIterator[RedisCache]:
    yield request.app.state.cache
