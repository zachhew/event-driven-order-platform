import json
from collections.abc import AsyncIterator
from typing import Any

from aiokafka import AIOKafkaConsumer, AIOKafkaProducer
from aiokafka.admin import AIOKafkaAdminClient, NewTopic

from order_platform.core.settings import Settings, get_settings
from order_platform.schemas.events import DeadLetterEvent, DomainEvent


def _json_serializer(value: dict[str, Any]) -> bytes:
    return json.dumps(value, default=str).encode("utf-8")


def _json_deserializer(value: bytes) -> dict[str, Any]:
    data = json.loads(value.decode("utf-8"))
    if not isinstance(data, dict):
        msg = "Kafka message value must be a JSON object"
        raise ValueError(msg)
    return data


class KafkaEventPublisher:
    def __init__(self, producer: AIOKafkaProducer, topic: str) -> None:
        self._producer = producer
        self._topic = topic

    @classmethod
    def from_settings(cls, settings: Settings | None = None) -> "KafkaEventPublisher":
        cfg = settings or get_settings()
        producer = AIOKafkaProducer(
            bootstrap_servers=cfg.kafka_bootstrap_servers,
            value_serializer=_json_serializer,
        )
        return cls(producer, cfg.kafka_order_events_topic)

    async def start(self) -> None:
        await self._producer.start()

    async def stop(self) -> None:
        await self._producer.stop()

    async def publish(self, event: DomainEvent) -> None:
        await self._producer.send_and_wait(
            self._topic,
            event.model_dump(mode="json"),
            key=event.event_id.encode("utf-8"),
        )

    async def publish_dlq(self, event: DeadLetterEvent, topic: str) -> None:
        await self._producer.send_and_wait(topic, event.model_dump(mode="json"))


class KafkaEventConsumer:
    def __init__(self, consumer: AIOKafkaConsumer) -> None:
        self._consumer = consumer

    @classmethod
    def from_settings(
        cls, topic: str, group_id: str, settings: Settings | None = None
    ) -> "KafkaEventConsumer":
        cfg = settings or get_settings()
        consumer = AIOKafkaConsumer(
            topic,
            bootstrap_servers=cfg.kafka_bootstrap_servers,
            group_id=group_id,
            enable_auto_commit=False,
            value_deserializer=_json_deserializer,
            auto_offset_reset="earliest",
        )
        return cls(consumer)

    async def start(self) -> None:
        await self._consumer.start()

    async def stop(self) -> None:
        await self._consumer.stop()

    async def commit(self) -> None:
        await self._consumer.commit()

    def __aiter__(self) -> AsyncIterator[Any]:
        return self._messages()

    async def _messages(self) -> AsyncIterator[Any]:
        async for message in self._consumer:
            yield message


async def ensure_topics(settings: Settings | None = None) -> None:
    cfg = settings or get_settings()
    admin = AIOKafkaAdminClient(bootstrap_servers=cfg.kafka_bootstrap_servers)
    await admin.start()
    try:
        existing = await admin.list_topics()
        topics = [
            NewTopic(cfg.kafka_order_events_topic, num_partitions=3, replication_factor=1),
            NewTopic(cfg.kafka_dlq_topic, num_partitions=1, replication_factor=1),
        ]
        missing = [topic for topic in topics if topic.name not in existing]
        if missing:
            await admin.create_topics(missing)
    finally:
        await admin.close()
