from typing import Any

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorCollection
from pymongo import ASCENDING
from pymongo.errors import DuplicateKeyError

from order_platform.core.settings import get_settings
from order_platform.schemas.events import DomainEvent


class MongoEventStore:
    def __init__(self, client: AsyncIOMotorClient[Any], database_name: str) -> None:
        self._client = client
        self._collection: AsyncIOMotorCollection[dict[str, Any]] = client[database_name][
            "raw_events"
        ]

    @classmethod
    def from_settings(cls) -> "MongoEventStore":
        settings = get_settings()
        return cls(AsyncIOMotorClient(settings.mongodb_url), settings.mongodb_db)

    async def ensure_indexes(self) -> None:
        await self._collection.create_index([("event_id", ASCENDING)], unique=True)
        await self._collection.create_index([("event_type", ASCENDING)])
        await self._collection.create_index([("occurred_at", ASCENDING)])

    async def insert_event(self, event: DomainEvent) -> bool:
        try:
            await self._collection.insert_one(event.model_dump(mode="json"))
            return True
        except DuplicateKeyError:
            return False

    def close(self) -> None:
        self._client.close()
