from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Protocol

from order_platform.core.enums import EventType
from order_platform.core.settings import get_settings
from order_platform.schemas.orders import AnalyticsSummary


class AnalyticsCache(Protocol):
    async def hgetall(self, key: str) -> dict[str, str]: ...

    async def hincrby(self, key: str, field: str, amount: int) -> None: ...

    async def expire(self, key: str, ttl_seconds: int) -> None: ...

    async def set_once(self, key: str, value: str, ttl_seconds: int) -> bool: ...


def analytics_key(day: str | None = None) -> str:
    if day is None:
        return "analytics:summary:today"
    return f"analytics:summary:{day}"


def money_to_cents(value: Any) -> int:
    amount = Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return int(amount * 100)


def cents_to_money(cents: int) -> Decimal:
    return (Decimal(cents) / Decimal(100)).quantize(Decimal("0.01"))


class AnalyticsService:
    def __init__(self, cache: AnalyticsCache, ttl_seconds: int | None = None) -> None:
        settings = get_settings()
        self._cache = cache
        self._ttl_seconds = ttl_seconds or settings.analytics_ttl_seconds

    async def apply_event(
        self, event_id: str, event_type: str, occurred_at: datetime, payload: dict[str, Any]
    ) -> bool:
        idempotency_key = f"idempotency:analytics:{event_id}"
        if not await self._cache.set_once(idempotency_key, "1", self._ttl_seconds):
            return False

        day = occurred_at.astimezone(UTC).date().isoformat()
        keys = {analytics_key(day)}
        if day == datetime.now(UTC).date().isoformat():
            keys.add(analytics_key())

        for key in keys:
            if event_type == EventType.ORDER_CREATED.value:
                await self._cache.hincrby(key, "orders_count", 1)
                await self._cache.hincrby(
                    key, "revenue_cents", money_to_cents(payload["total_amount"])
                )
            elif event_type == EventType.ORDER_CANCELLED.value:
                await self._cache.hincrby(key, "cancelled_orders_count", 1)
            await self._cache.expire(key, self._ttl_seconds)

        return True

    async def get_today_summary(self) -> AnalyticsSummary:
        values = await self._cache.hgetall(analytics_key())
        orders_count = int(values.get("orders_count", "0"))
        revenue_cents = int(values.get("revenue_cents", "0"))
        cancelled = int(values.get("cancelled_orders_count", "0"))
        revenue = cents_to_money(revenue_cents)
        average = cents_to_money(revenue_cents // orders_count) if orders_count else Decimal("0.00")
        return AnalyticsSummary(
            date=datetime.now(UTC).date().isoformat(),
            orders_count=orders_count,
            revenue=revenue,
            cancelled_orders_count=cancelled,
            average_check=average,
        )
