from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from order_platform.api.routes import router
from order_platform.core.settings import get_settings
from order_platform.infrastructure.cache import RedisCache
from order_platform.infrastructure.kafka import KafkaEventPublisher, ensure_topics


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    cache = RedisCache.from_settings()
    publisher = KafkaEventPublisher.from_settings(settings)
    await ensure_topics(settings)
    await publisher.start()
    app.state.cache = cache
    app.state.publisher = publisher
    try:
        yield
    finally:
        await publisher.stop()
        await cache.close()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)
    app.include_router(router)
    return app


app = create_app()
