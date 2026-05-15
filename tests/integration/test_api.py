from collections.abc import AsyncIterator
from decimal import Decimal

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from tests.conftest import MemoryCache, MemoryPublisher

from order_platform.api.deps import get_cache, get_publisher
from order_platform.api.routes import router
from order_platform.db.session import get_session


@pytest.mark.asyncio
async def test_create_and_get_order_api(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    cache = MemoryCache()
    publisher = MemoryPublisher()
    app = FastAPI()
    app.include_router(router)

    async def override_session() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    app.dependency_overrides[get_cache] = lambda: cache
    app.dependency_overrides[get_publisher] = lambda: publisher

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        create_response = await client.post(
            "/orders",
            json={"user_id": "user-1", "items": [{"sku": "SKU-1", "quantity": 2, "price": "9.99"}]},
        )
        assert create_response.status_code == 201
        created = create_response.json()
        assert Decimal(created["total_amount"]) == Decimal("19.98")

        status_response = await client.get(f"/orders/{created['order_id']}/status")
        assert status_response.status_code == 200
        assert status_response.json()["status"] == "pending"

        pay_response = await client.post(f"/orders/{created['order_id']}/pay")
        assert pay_response.status_code == 200
        assert pay_response.json()["status"] == "paid"

    assert len(publisher.events) == 2
