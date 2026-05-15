from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from order_platform.api.deps import get_cache, get_publisher
from order_platform.core.errors import InvalidOrderTransitionError, OrderNotFoundError
from order_platform.db.session import get_session
from order_platform.infrastructure.cache import RedisCache
from order_platform.infrastructure.kafka import KafkaEventPublisher
from order_platform.schemas.orders import AnalyticsSummary, OrderCreate, OrderRead, OrderStatusRead
from order_platform.services.analytics import AnalyticsService
from order_platform.services.orders import OrderService

router = APIRouter()


def order_service(
    session: AsyncSession = Depends(get_session),
    cache: RedisCache = Depends(get_cache),
    publisher: KafkaEventPublisher = Depends(get_publisher),
) -> OrderService:
    return OrderService(session=session, cache=cache, publisher=publisher)


def analytics_service(cache: RedisCache = Depends(get_cache)) -> AnalyticsService:
    return AnalyticsService(cache=cache)


@router.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.post(
    "/orders", response_model=OrderRead, status_code=status.HTTP_201_CREATED, tags=["orders"]
)
async def create_order(
    command: OrderCreate, service: OrderService = Depends(order_service)
) -> OrderRead:
    return await service.create_order(command)


@router.get("/orders/{order_id}", response_model=OrderRead, tags=["orders"])
async def get_order(order_id: str, service: OrderService = Depends(order_service)) -> OrderRead:
    try:
        return await service.get_order(order_id)
    except OrderNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/orders/{order_id}/status", response_model=OrderStatusRead, tags=["orders"])
async def get_order_status(
    order_id: str, service: OrderService = Depends(order_service)
) -> OrderStatusRead:
    try:
        return await service.get_status(order_id)
    except OrderNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/orders/{order_id}/pay", response_model=OrderRead, tags=["orders"])
async def pay_order(order_id: str, service: OrderService = Depends(order_service)) -> OrderRead:
    try:
        return await service.mark_paid(order_id)
    except OrderNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InvalidOrderTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.post("/orders/{order_id}/cancel", response_model=OrderRead, tags=["orders"])
async def cancel_order(order_id: str, service: OrderService = Depends(order_service)) -> OrderRead:
    try:
        return await service.cancel(order_id)
    except OrderNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InvalidOrderTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.get("/analytics/summary", response_model=AnalyticsSummary, tags=["analytics"])
async def analytics_summary(
    service: AnalyticsService = Depends(analytics_service),
) -> AnalyticsSummary:
    return await service.get_today_summary()
