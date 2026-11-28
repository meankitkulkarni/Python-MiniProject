"""Translate HTTP requests into CanteenService calls.

FastAPI performs request validation and response serialization here. This
layer intentionally contains no pricing or persistence logic.
"""
from typing import Optional

from fastapi import APIRouter, Depends, Query, Request, Response, status

from .models import (Bill, MenuItem, MenuItemCreate, MenuItemUpdate, Order,
                     OrderCreate, OrderStatus, OrderStatusUpdate)
from .services import CanteenService


def get_service(request: Request) -> CanteenService:
    """Retrieve the shared canteen service attached to the FastAPI app."""
    return request.app.state.service


menu_router = APIRouter(prefix="/menu", tags=["menu"])
order_router = APIRouter(prefix="/orders", tags=["orders"])


@menu_router.get("", response_model=list[MenuItem])
def list_menu(available_only: bool = False, svc: CanteenService = Depends(get_service)):
    """Return all menu items, or only available items when requested."""
    return svc.list_menu(available_only)


@menu_router.post("", response_model=MenuItem, status_code=status.HTTP_201_CREATED)
def create_menu_item(payload: MenuItemCreate, svc: CanteenService = Depends(get_service)):
    """Create and return a validated menu item."""
    return svc.create_menu_item(payload)


@menu_router.get("/{item_id}", response_model=MenuItem)
def get_menu_item(item_id: int, svc: CanteenService = Depends(get_service)):
    """Return one menu item by numeric ID."""
    return svc.get_menu_item(item_id)


@menu_router.patch("/{item_id}", response_model=MenuItem)
def update_menu_item(item_id: int, payload: MenuItemUpdate, svc: CanteenService = Depends(get_service)):
    """Apply validated partial changes to a menu item."""
    return svc.update_menu_item(item_id, payload)


@menu_router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_menu_item(item_id: int, svc: CanteenService = Depends(get_service)):
    """Delete a menu item and return an empty 204 response."""
    svc.delete_menu_item(item_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@order_router.post("", response_model=Order, status_code=status.HTTP_201_CREATED)
def create_order(payload: OrderCreate, svc: CanteenService = Depends(get_service)):
    """Validate and create a new order and its initial bill."""
    return svc.create_order(payload)


@order_router.get("", response_model=list[Order])
def list_orders(status_filter: Optional[OrderStatus] = Query(default=None, alias="status"),
                svc: CanteenService = Depends(get_service)):
    """List every order or filter the list by an order status."""
    return svc.list_orders(status_filter)


@order_router.get("/{order_id}", response_model=Order)
def get_order(order_id: int, svc: CanteenService = Depends(get_service)):
    """Return one order, including its snapshotted line items and totals."""
    return svc.get_order(order_id)


@order_router.patch("/{order_id}/status", response_model=Order)
def update_order_status(order_id: int, payload: OrderStatusUpdate,
                        svc: CanteenService = Depends(get_service)):
    """Move an order to a validated new status."""
    return svc.update_order_status(order_id, payload.status)


@order_router.get("/{order_id}/bill", response_model=Bill)
def get_bill(order_id: int, svc: CanteenService = Depends(get_service)):
    """Return the bill and pricing rule for an existing order."""
    return svc.get_bill(order_id)
