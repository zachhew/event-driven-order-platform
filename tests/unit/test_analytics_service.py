from datetime import UTC, datetime
from decimal import Decimal

import pytest
from tests.conftest import MemoryCache

from order_platform.core.enums import EventType
from order_platform.services.analytics import AnalyticsService


@pytest.mark.asyncio
async def test_analytics_summary_is_updated_idempotently() -> None:
    cache = MemoryCache()
    service = AnalyticsService(cache=cache, ttl_seconds=120)

    applied = await service.apply_event(
        event_id="event-1",
        event_type=EventType.ORDER_CREATED.value,
        occurred_at=datetime.now(UTC),
        payload={"total_amount": "12.30"},
    )
    duplicate = await service.apply_event(
        event_id="event-1",
        event_type=EventType.ORDER_CREATED.value,
        occurred_at=datetime.now(UTC),
        payload={"total_amount": "12.30"},
    )

    summary = await service.get_today_summary()
    assert applied is True
    assert duplicate is False
    assert summary.orders_count == 1
    assert summary.revenue == Decimal("12.30")
    assert summary.average_check == Decimal("12.30")
