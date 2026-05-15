from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from order_platform.models.order import ProcessedEvent


class ProcessedEventRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def exists(self, event_id: str) -> bool:
        result = await self._session.execute(
            select(ProcessedEvent.event_id).where(ProcessedEvent.event_id == event_id)
        )
        return result.scalar_one_or_none() is not None

    async def add(self, event_id: str, event_type: str) -> bool:
        self._session.add(ProcessedEvent(event_id=event_id, event_type=event_type))
        try:
            await self._session.commit()
            return True
        except IntegrityError:
            await self._session.rollback()
            return False
