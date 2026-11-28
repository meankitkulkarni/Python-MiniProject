"""Business logic: menu rules, order creation, pricing, status workflow."""
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal

from .models import MenuItemCreate, MenuItemUpdate, OrderCreate, OrderStatus
from .storage import JsonStore

# ---- Pricing rule (project-defined teaching rule, documented in README) ----
DISCOUNT_THRESHOLD = Decimal("200.00")  # subtotal at or above this gets a discount
DISCOUNT_RATE = Decimal("0.10")         # 10% off the subtotal
TAX_RATE = Decimal("0.05")              # 5% tax on the DISCOUNTED amount
PRICING_RULE = (
    "discount = 10% of subtotal if subtotal >= 200.00 else 0; "
    "tax = 5% of (subtotal - discount); total = subtotal - discount + tax; "
    "all amounts rounded half-up to 2 decimals"
)

# Allowed status moves. Anything else is a conflict (HTTP 409).
TRANSITIONS = {
    OrderStatus.PLACED: {OrderStatus.PREPARING, OrderStatus.CANCELLED},
    OrderStatus.PREPARING: {OrderStatus.READY, OrderStatus.CANCELLED},
    OrderStatus.READY: {OrderStatus.COMPLETED},
    OrderStatus.COMPLETED: set(),
    OrderStatus.CANCELLED: set(),
}


class NotFoundError(Exception):
    """Raised when a requested menu item or order cannot be found."""
    pass


class ConflictError(Exception):
    """Raised for unavailable products or illegal order-status transitions."""
    pass


def money(value: Decimal) -> Decimal:
    """Round a decimal monetary amount to two places using half-up rounding."""
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def calculate_bill(lines: list[tuple[Decimal, int]]) -> dict:
    """Calculate subtotal, discount, tax, and total from (price, quantity) lines.

    This pure function does not read or write storage, making billing rules
    deterministic and straightforward to test.
    """
    subtotal = money(sum((price * qty for price, qty in lines), Decimal("0")))
    discount = money(subtotal * DISCOUNT_RATE) if subtotal >= DISCOUNT_THRESHOLD else Decimal("0.00")
    taxable = subtotal - discount
    tax = money(taxable * TAX_RATE)
    total = money(taxable + tax)
    return {"subtotal": float(subtotal), "discount": float(discount),
            "tax": float(tax), "total": float(total)}


class CanteenService:
    def __init__(self, menu_store: JsonStore, order_store: JsonStore):
        """Connect the business logic to separate JSON stores for menu and orders."""
        self.menu_store = menu_store
        self.order_store = order_store

    # ---------------- menu ----------------
    def list_menu(self, available_only: bool = False) -> list[dict]:
        """Load menu records and optionally exclude unavailable items."""
        items = self.menu_store.load()["items"]
        return [i for i in items if i["available"]] if available_only else items

    def get_menu_item(self, item_id: int) -> dict:
        """Find a menu record by ID or raise a not-found domain error."""
        for item in self.menu_store.load()["items"]:
            if item["item_id"] == item_id:
                return item
        raise NotFoundError(f"Menu item {item_id} does not exist.")

    def create_menu_item(self, payload: MenuItemCreate) -> dict:
        """Allocate the next menu ID, append the item, and persist it."""
        with self.menu_store.lock:
            data = self.menu_store.load()
            item = {"item_id": data["next_id"], **payload.model_dump()}
            data["items"].append(item)
            data["next_id"] += 1  # counter never goes down, so IDs are not reused after delete
            self.menu_store.save(data)
            return item

    def update_menu_item(self, item_id: int, payload: MenuItemUpdate) -> dict:
        """Apply supplied PATCH fields to one menu record under the store lock."""
        with self.menu_store.lock:
            data = self.menu_store.load()
            for item in data["items"]:
                if item["item_id"] == item_id:
                    item.update(payload.model_dump(exclude_unset=True, exclude_none=True))
                    self.menu_store.save(data)
                    return item
        raise NotFoundError(f"Menu item {item_id} does not exist.")

    def delete_menu_item(self, item_id: int) -> None:
        """Remove a menu record if it exists, preserving its next-ID counter."""
        with self.menu_store.lock:
            data = self.menu_store.load()
            kept = [i for i in data["items"] if i["item_id"] != item_id]
            if len(kept) == len(data["items"]):
                raise NotFoundError(f"Menu item {item_id} does not exist.")
            data["items"] = kept
            self.menu_store.save(data)

    # ---------------- orders ----------------
    def create_order(self, payload: OrderCreate) -> dict:
        """Validate items, snapshot prices/names, calculate a bill, and save an order."""
        # Merge duplicate lines (item 1 x2 + item 1 x3 -> item 1 x5).
        wanted: dict[int, int] = {}
        for line in payload.items:
            wanted[line.item_id] = wanted.get(line.item_id, 0) + line.quantity

        menu = {i["item_id"]: i for i in self.menu_store.load()["items"]}
        lines = []
        for item_id, qty in wanted.items():
            item = menu.get(item_id)
            if item is None:
                raise NotFoundError(f"Menu item {item_id} does not exist.")
            if not item["available"]:
                raise ConflictError(f"'{item['name']}' (id {item_id}) is currently unavailable.")
            unit = Decimal(str(item["price"]))
            lines.append({"item_id": item_id, "name": item["name"], "unit_price": float(unit),
                          "quantity": qty, "line_total": float(money(unit * qty))})

        bill = calculate_bill([(Decimal(str(l["unit_price"])), l["quantity"]) for l in lines])
        with self.order_store.lock:
            data = self.order_store.load()
            order = {
                "order_id": data["next_id"],
                "customer_name": payload.customer_name,
                "status": OrderStatus.PLACED.value,
                "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "items": lines,
                **bill,
            }
            data["orders"].append(order)
            data["next_id"] += 1
            self.order_store.save(data)
            return order

    def list_orders(self, status: OrderStatus | None = None) -> list[dict]:
        """Load orders and optionally return only records in one status."""
        orders = self.order_store.load()["orders"]
        return [o for o in orders if o["status"] == status.value] if status else orders

    def get_order(self, order_id: int) -> dict:
        """Find an order by ID or raise a not-found domain error."""
        for order in self.order_store.load()["orders"]:
            if order["order_id"] == order_id:
                return order
        raise NotFoundError(f"Order {order_id} does not exist.")

    def update_order_status(self, order_id: int, new_status: OrderStatus) -> dict:
        """Apply an allowed status transition and persist it atomically."""
        with self.order_store.lock:
            data = self.order_store.load()
            for order in data["orders"]:
                if order["order_id"] == order_id:
                    current = OrderStatus(order["status"])
                    if new_status not in TRANSITIONS[current]:
                        raise ConflictError(
                            f"Cannot move order {order_id} from '{current.value}' to '{new_status.value}'.")
                    order["status"] = new_status.value
                    self.order_store.save(data)
                    return order
        raise NotFoundError(f"Order {order_id} does not exist.")

    def get_bill(self, order_id: int) -> dict:
        """Build a bill response from an order's saved totals and line snapshots."""
        order = self.get_order(order_id)
        return {k: order[k] for k in ("order_id", "items", "subtotal", "discount", "tax", "total")} \
            | {"pricing_rule": PRICING_RULE}
