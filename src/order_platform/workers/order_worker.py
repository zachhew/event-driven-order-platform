import asyncio
import logging
from typing import Any

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import async_sessionmaker

from order_platform.core.settings import get_settings
from order_platform.db.session import engine
from order_platform.infrastructure.cache import RedisCache
from order_platform.infrastructure.kafka import (
    KafkaEventConsumer,
    KafkaEventPublisher,
    ensure_topics,
)
from order_platform.infrastructure.mongo import MongoEventStore
from order_platform.repositories.events import ProcessedEventRepository
from order_platform.schemas.events import DeadLetterEvent, DomainEvent

logger = logging.getLogger(__name__)


class OrderEventProcessor:
    def __init__(
        self,
        session_factory: async_sessionmaker[Any],
        event_store: MongoEventStore,
        cache: RedisCache,
        idempotency_ttl_seconds: int = 86_400,
    ) -> None:
        self._session_factory = session_factory
        self._event_store = event_store
        self._cache = cache
        self._idempotency_ttl_seconds = idempotency_ttl_seconds

    async def process(self, event: DomainEvent) -> bool:
        redis_key = f"idempotency:{event.event_id}"
        if not await self._cache.set_once(redis_key, "processing", self._idempotency_ttl_seconds):
            async with self._session_factory() as session:
                if await ProcessedEventRepository(session).exists(event.event_id):
                    logger.info("event already processed", extra={"event_id": event.event_id})
                    return False

        async with self._session_factory() as session:
            repo = ProcessedEventRepository(session)
            if await repo.exists(event.event_id):
                logger.info("event already processed", extra={"event_id": event.event_id})
                return False

        await self._event_store.insert_event(event)

        async with self._session_factory() as session:
            inserted = await ProcessedEventRepository(session).add(
                event.event_id, str(event.event_type)
            )
            await self._cache.set_once(redis_key, "processed", self._idempotency_ttl_seconds)
            return inserted


async def _handle_message(
    raw_event: dict[str, Any],
    processor: OrderEventProcessor,
    publisher: KafkaEventPublisher,
) -> None:
    settings = get_settings()
    try:
        event = DomainEvent.model_validate(raw_event)
    except ValidationError as exc:
        await publisher.publish_dlq(
            DeadLetterEvent(event=raw_event, error=str(exc)),
            settings.kafka_dlq_topic,
        )
        return

    last_error: Exception | None = None
    for attempt in range(1, settings.worker_max_retries + 1):
        try:
            await processor.process(event)
            return
        except Exception as exc:
            last_error = exc
            logger.exception(
                "failed to process order event",
                extra={"event_id": event.event_id, "attempt": attempt},
            )
            await asyncio.sleep(min(attempt, 5))

    await publisher.publish_dlq(
        DeadLetterEvent(event=raw_event, error=str(last_error)),
        settings.kafka_dlq_topic,
    )


async def run() -> None:
    logging.basicConfig(level=get_settings().log_level)
    settings = get_settings()
    await ensure_topics(settings)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    event_store = MongoEventStore.from_settings()
    await event_store.ensure_indexes()
    cache = RedisCache.from_settings()
    consumer = KafkaEventConsumer.from_settings(
        topic=settings.kafka_order_events_topic,
        group_id=settings.kafka_order_worker_group,
        settings=settings,
    )
    publisher = KafkaEventPublisher.from_settings(settings)
    processor = OrderEventProcessor(session_factory, event_store, cache)

    await consumer.start()
    await publisher.start()
    try:
        async for message in consumer:
            await _handle_message(message.value, processor, publisher)
            await consumer.commit()
    finally:
        await consumer.stop()
        await publisher.stop()
        event_store.close()
        await cache.close()


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
