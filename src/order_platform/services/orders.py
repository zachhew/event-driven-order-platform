from decimal import Decimal
from typing import Any, Protocol

from sqlalchemy.ext.asyncio import AsyncSession

from order_platform.core.enums import EventType, OrderStatus
from order_platform.core.errors import InvalidOrderTransitionError, OrderNotFoundError
from order_platform.core.settings import get_settings
from order_platform.models.order import Order, OrderItem
from order_platform.repositories.orders import OrderRepository
from order_platform.schemas.events import DomainEvent
from order_platform.schemas.orders import OrderCreate, OrderRead, OrderStatusRead


class OrderCache(Protocol):
    async def get_json(self, key: str) -> dict[str, Any] | None: ...

    async def set_json(self, key: str, value: dict[str, Any], ttl_seconds: int) -> None: ...

    async def delete(self, *keys: str) -> None: ...


class EventPublisher(Protocol):
    async def publish(self, event: DomainEvent) -> None: ...


def order_status_key(order_id: str) -> str:
    return f"order:{order_id}:status"


def order_details_key(order_id: str) -> str:
    return f"order:{order_id}:details"


class OrderService:
    def __init__(
        self,
        session: AsyncSession,
        cache: OrderCache,
        publisher: EventPublisher,
        cache_ttl_seconds: int | None = None,
    ) -> None:
        self._session = session
        self._repo = OrderRepository(session)
        self._cache = cache
        self._publisher = publisher
        self._cache_ttl_seconds = cache_ttl_seconds or get_settings().cache_ttl_seconds

    async def create_order(self, command: OrderCreate) -> OrderRead:
        total_amount = sum((item.price * item.quantity for item in command.items), Decimal("0.00"))
        order = Order(
            user_id=command.user_id,
            status=OrderStatus.PENDING.value,
            total_amount=total_amount,
            items=[
                OrderItem(sku=item.sku, quantity=item.quantity, price=item.price)
                for item in command.items
            ],
        )
        order = await self._repo.add(order)
        await self._session.commit()
        await self._session.refresh(order)
        await self._session.refresh(order, attribute_names=["items"])

        event = DomainEvent(
            event_type=EventType.ORDER_CREATED,
            payload={
                "order_id": order.order_id,
                "user_id": order.user_id,
                "total_amount": str(order.total_amount),
            },
        )
        await self._publisher.publish(event)
        return OrderRead.model_validate(order)

    async def get_order(self, order_id: str) -> OrderRead:
        cached = await self._cache.get_json(order_details_key(order_id))
        if cached is not None:
            return OrderRead.model_validate(cached)

        order = await self._get_existing_order(order_id)
        dto = OrderRead.model_validate(order)
        await self._cache.set_json(
            order_details_key(order_id),
            dto.model_dump(mode="json"),
            self._cache_ttl_seconds,
        )
        return dto

    async def get_status(self, order_id: str) -> OrderStatusRead:
        cached = await self._cache.get_json(order_status_key(order_id))
        if cached is not None:
            return OrderStatusRead.model_validate(cached)

        order = await self._get_existing_order(order_id)
        dto = OrderStatusRead(order_id=order.order_id, status=OrderStatus(order.status))
        await self._cache.set_json(
            order_status_key(order_id),
            dto.model_dump(mode="json"),
            self._cache_ttl_seconds,
        )
        return dto

    async def mark_paid(self, order_id: str) -> OrderRead:
        order = await self._get_existing_order(order_id)
        if order.status != OrderStatus.PENDING.value:
            raise InvalidOrderTransitionError(order.status, OrderStatus.PAID.value)
        return await self._transition(order, OrderStatus.PAID, EventType.ORDER_PAID)

    async def cancel(self, order_id: str) -> OrderRead:
        order = await self._get_existing_order(order_id)
        if order.status in {OrderStatus.CANCELLED.value, OrderStatus.DELIVERED.value}:
            raise InvalidOrderTransitionError(order.status, OrderStatus.CANCELLED.value)
        return await self._transition(order, OrderStatus.CANCELLED, EventType.ORDER_CANCELLED)

    async def _transition(
        self, order: Order, status: OrderStatus, event_type: EventType
    ) -> OrderRead:
        order.status = status.value
        await self._session.commit()
        await self._session.refresh(order)
        await self._session.refresh(order, attribute_names=["items"])
        await self._cache.delete(
            order_status_key(order.order_id), order_details_key(order.order_id)
        )
        await self._publisher.publish(
            DomainEvent(
                event_type=event_type,
                payload={
                    "order_id": order.order_id,
                    "user_id": order.user_id,
                    "total_amount": str(order.total_amount),
                },
            )
        )
        return OrderRead.model_validate(order)

    async def _get_existing_order(self, order_id: str) -> Order:
        order = await self._repo.get(order_id)
        if order is None:
            raise OrderNotFoundError(order_id)
        return order
