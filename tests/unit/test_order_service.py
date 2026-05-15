from decimal import Decimal

import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from tests.conftest import MemoryCache, MemoryPublisher

from order_platform.core.enums import EventType, OrderStatus
from order_platform.core.errors import InvalidOrderTransitionError
from order_platform.schemas.orders import OrderCreate, OrderItemCreate
from order_platform.services.orders import OrderService, order_details_key, order_status_key


@pytest.mark.asyncio
async def test_create_order_persists_order_and_publishes_event(session: AsyncSession) -> None:
    cache = MemoryCache()
    publisher = MemoryPublisher()
    service = OrderService(session=session, cache=cache, publisher=publisher, cache_ttl_seconds=60)

    order = await service.create_order(
        OrderCreate(
            user_id="user-1",
            items=[
                OrderItemCreate(sku="SKU-1", quantity=2, price=Decimal("10.50")),
                OrderItemCreate(sku="SKU-2", quantity=1, price=Decimal("5.00")),
            ],
        )
    )

    assert order.status == OrderStatus.PENDING
    assert order.total_amount == Decimal("26.00")
    assert len(order.items) == 2
    assert publisher.events[0].event_type == EventType.ORDER_CREATED
    assert publisher.events[0].payload["order_id"] == order.order_id


@pytest.mark.asyncio
async def test_get_status_uses_cache_aside(session: AsyncSession) -> None:
    cache = MemoryCache()
    publisher = MemoryPublisher()
    service = OrderService(session=session, cache=cache, publisher=publisher, cache_ttl_seconds=60)
    order = await service.create_order(
        OrderCreate(
            user_id="user-1",
            items=[OrderItemCreate(sku="SKU-1", quantity=1, price=Decimal("7.00"))],
        )
    )

    status = await service.get_status(order.order_id)

    assert status.status == OrderStatus.PENDING
    assert cache.values[order_status_key(order.order_id)]["status"] == OrderStatus.PENDING


@pytest.mark.asyncio
async def test_status_change_invalidates_order_cache(session: AsyncSession) -> None:
    cache = MemoryCache()
    publisher = MemoryPublisher()
    service = OrderService(session=session, cache=cache, publisher=publisher, cache_ttl_seconds=60)
    order = await service.create_order(
        OrderCreate(
            user_id="user-1",
            items=[OrderItemCreate(sku="SKU-1", quantity=1, price=Decimal("7.00"))],
        )
    )
    await service.get_order(order.order_id)
    await service.get_status(order.order_id)

    paid = await service.mark_paid(order.order_id)

    assert paid.status == OrderStatus.PAID
    assert order_status_key(order.order_id) not in cache.values
    assert order_details_key(order.order_id) not in cache.values
    assert publisher.events[-1].event_type == EventType.ORDER_PAID


@pytest.mark.asyncio
async def test_cannot_pay_cancelled_order(session: AsyncSession) -> None:
    cache = MemoryCache()
    publisher = MemoryPublisher()
    service = OrderService(session=session, cache=cache, publisher=publisher, cache_ttl_seconds=60)
    order = await service.create_order(
        OrderCreate(
            user_id="user-1",
            items=[OrderItemCreate(sku="SKU-1", quantity=1, price=Decimal("7.00"))],
        )
    )
    await service.cancel(order.order_id)

    with pytest.raises(InvalidOrderTransitionError):
        await service.mark_paid(order.order_id)
