"""Pydantic request/response models (validation lives here)."""
from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def _two_decimals(value: float) -> float:
    """Reject prices that have more than two meaningful decimal places."""
    if round(value, 2) != value:
        raise ValueError("price must have at most 2 decimal places")
    return value


class MenuItemCreate(BaseModel):
    """Request model for a new menu item."""
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=60)
    price: float = Field(gt=0, le=10000)
    available: bool = True

    _check_price = field_validator("price")(_two_decimals)


class MenuItemUpdate(BaseModel):
    """PATCH body that accepts only optional, non-null supplied fields."""
    model_config = ConfigDict(str_strip_whitespace=True)
    name: Optional[str] = Field(default=None, min_length=1, max_length=60)
    price: Optional[float] = Field(default=None, gt=0, le=10000)
    available: Optional[bool] = None

    @field_validator("price")
    @classmethod
    def _check_price(cls, v):
        """Validate an optional menu price when it is present."""
        return v if v is None else _two_decimals(v)

    @model_validator(mode="after")
    def _at_least_one_real_change(self):
        """Require at least one field and reject every supplied null value."""
        if not self.model_fields_set:
            raise ValueError("PATCH body must contain at least one field to change")
        nulls = [f for f in self.model_fields_set if getattr(self, f) is None]
        if nulls:
            raise ValueError(f"fields cannot be null: {nulls}")
        return self


class MenuItem(MenuItemCreate):
    """Response model for a persisted menu item."""
    item_id: int


class OrderLineIn(BaseModel):
    """One requested menu item and quantity in an order."""
    item_id: int = Field(ge=1)
    quantity: int = Field(gt=0, le=100)


class OrderCreate(BaseModel):
    """Request model for a new order."""
    model_config = ConfigDict(str_strip_whitespace=True)
    customer_name: Optional[str] = Field(default=None, max_length=50)
    items: list[OrderLineIn] = Field(min_length=1)


class OrderStatus(str, Enum):
    """States in the order workflow."""
    PLACED = "placed"
    PREPARING = "preparing"
    READY = "ready"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class OrderStatusUpdate(BaseModel):
    """Request model containing the order's next status."""
    status: OrderStatus


class OrderLineOut(BaseModel):
    """Order line snapshot that preserves historical name and price data."""
    item_id: int
    name: str          # snapshot: later menu edits must not change old bills
    unit_price: float  # snapshot
    quantity: int
    line_total: float


class Order(BaseModel):
    """Full persisted order response."""
    order_id: int
    customer_name: Optional[str] = None
    status: OrderStatus
    created_at: str
    items: list[OrderLineOut]
    subtotal: float
    discount: float
    tax: float
    total: float


class Bill(BaseModel):
    """Bill response containing line snapshots, totals, and pricing details."""
    order_id: int
    items: list[OrderLineOut]
    subtotal: float
    discount: float
    tax: float
    total: float
    pricing_rule: str
    payment_status: str = "SIMULATED - no real payment is processed by this prototype"
