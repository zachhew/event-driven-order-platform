import asyncio
import logging
from typing import Any

from pydantic import ValidationError

from order_platform.core.settings import get_settings
from order_platform.infrastructure.cache import RedisCache
from order_platform.infrastructure.kafka import (
    KafkaEventConsumer,
    KafkaEventPublisher,
    ensure_topics,
)
from order_platform.schemas.events import DeadLetterEvent, DomainEvent
from order_platform.services.analytics import AnalyticsService

logger = logging.getLogger(__name__)


async def _handle_message(
    raw_event: dict[str, Any],
    service: AnalyticsService,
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
            await service.apply_event(
                event_id=event.event_id,
                event_type=str(event.event_type),
                occurred_at=event.occurred_at,
                payload=event.payload,
            )
            return
        except Exception as exc:
            last_error = exc
            logger.exception(
                "failed to update analytics",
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

    cache = RedisCache.from_settings()
    service = AnalyticsService(cache)
    consumer = KafkaEventConsumer.from_settings(
        topic=settings.kafka_order_events_topic,
        group_id=settings.kafka_analytics_worker_group,
        settings=settings,
    )
    publisher = KafkaEventPublisher.from_settings(settings)

    await consumer.start()
    await publisher.start()
    try:
        async for message in consumer:
            await _handle_message(message.value, service, publisher)
            await consumer.commit()
    finally:
        await consumer.stop()
        await publisher.stop()
        await cache.close()


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
