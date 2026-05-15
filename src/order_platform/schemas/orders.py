from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from order_platform.core.enums import OrderStatus


class OrderItemCreate(BaseModel):
    sku: str = Field(min_length=1, max_length=128)
    quantity: int = Field(gt=0)
    price: Decimal = Field(gt=0, decimal_places=2)


class OrderCreate(BaseModel):
    user_id: str = Field(min_length=1, max_length=64)
    items: list[OrderItemCreate] = Field(min_length=1)

    @field_validator("items")
    @classmethod
    def ensure_unique_skus(cls, items: list[OrderItemCreate]) -> list[OrderItemCreate]:
        skus = [item.sku for item in items]
        if len(skus) != len(set(skus)):
            raise ValueError("Order item SKUs must be unique")
        return items


class OrderItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    item_id: str
    sku: str
    quantity: int
    price: Decimal


class OrderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True, use_enum_values=True)

    order_id: str
    user_id: str
    status: OrderStatus
    total_amount: Decimal
    created_at: datetime
    updated_at: datetime
    items: list[OrderItemRead]


class OrderStatusRead(BaseModel):
    order_id: str
    status: OrderStatus


class AnalyticsSummary(BaseModel):
    date: str
    orders_count: int = 0
    revenue: Decimal = Decimal("0.00")
    cancelled_orders_count: int = 0
    average_check: Decimal = Decimal("0.00")
