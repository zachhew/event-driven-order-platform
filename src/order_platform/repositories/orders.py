from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from order_platform.models.order import Order


class OrderRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, order: Order) -> Order:
        self._session.add(order)
        await self._session.flush()
        await self._session.refresh(order, attribute_names=["items"])
        return order

    async def get(self, order_id: str) -> Order | None:
        result = await self._session.execute(
            select(Order).options(selectinload(Order.items)).where(Order.order_id == order_id)
        )
        return result.scalar_one_or_none()
