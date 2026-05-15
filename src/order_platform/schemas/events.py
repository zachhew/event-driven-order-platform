from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from order_platform.core.enums import EventType


class DomainEvent(BaseModel):
    model_config = ConfigDict(use_enum_values=True)

    event_id: str = Field(default_factory=lambda: str(uuid4()))
    event_type: EventType
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    payload: dict[str, Any]


class DeadLetterEvent(BaseModel):
    event: dict[str, Any]
    error: str
    failed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
