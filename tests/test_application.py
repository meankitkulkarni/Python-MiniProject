import json
import threading
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from canteen.main import create_app
from canteen.services import calculate_bill


@pytest.fixture
def data_dir(tmp_path):
    return tmp_path / "data"


@pytest.fixture
def client(data_dir):
    return TestClient(create_app(data_dir))


def add_item(client, name="Samosa", price=15.0, available=True):
    r = client.post("/menu", json={"name": name, "price": price, "available": available})
    assert r.status_code == 201
    return r.json()


# ---------- success paths ----------
def test_menu_crud_success(client):
    item = add_item(client)
    assert item["item_id"] == 1
    assert client.get("/menu").json() == [item]
    assert client.get("/menu/1").json()["name"] == "Samosa"
    r = client.patch("/menu/1", json={"price": 18.5})
    assert r.status_code == 200 and r.json()["price"] == 18.5
    assert r.json()["name"] == "Samosa"  # untouched fields stay
    assert client.delete("/menu/1").status_code == 204
    assert client.get("/menu").json() == []


def test_order_without_discount(client):
    add_item(client, "Samosa", 15.0)
    r = client.post("/orders", json={"items": [{"item_id": 1, "quantity": 2}]})
    assert r.status_code == 201
    o = r.json()
    # subtotal 30.00, no discount, tax 1.50, total 31.50
    assert (o["subtotal"], o["discount"], o["tax"], o["total"]) == (30.0, 0.0, 1.5, 31.5)
    assert o["status"] == "placed"


def test_order_with_discount_boundary_and_bill(client):
    add_item(client, "Thali", 100.0)
    r = client.post("/orders", json={"customer_name": "Asha", "items": [{"item_id": 1, "quantity": 2}]})
    o = r.json()
    # subtotal exactly 200 -> discount applies: 20.00; tax 5% of 180 = 9.00; total 189.00
    assert (o["subtotal"], o["discount"], o["tax"], o["total"]) == (200.0, 20.0, 9.0, 189.0)
    bill = client.get(f"/orders/{o['order_id']}/bill").json()
    assert bill["total"] == 189.0
    assert "SIMULATED" in bill["payment_status"]


def test_duplicate_lines_are_merged(client):
    add_item(client, "Samosa", 15.0)
    r = client.post("/orders", json={"items": [{"item_id": 1, "quantity": 2}, {"item_id": 1, "quantity": 3}]})
    assert r.json()["items"][0]["quantity"] == 5


def test_status_workflow(client):
    add_item(client)
    client.post("/orders", json={"items": [{"item_id": 1, "quantity": 1}]})
    for s in ("preparing", "ready", "completed"):
        r = client.patch("/orders/1/status", json={"status": s})
        assert r.status_code == 200 and r.json()["status"] == s


def test_old_bill_unchanged_after_price_change(client):
    add_item(client, "Samosa", 15.0)
    client.post("/orders", json={"items": [{"item_id": 1, "quantity": 1}]})
    client.patch("/menu/1", json={"price": 99.0})
    assert client.get("/orders/1").json()["items"][0]["unit_price"] == 15.0


# ---------- missing IDs ----------
@pytest.mark.parametrize("method,url,body", [
    ("get", "/menu/99", None),
    ("patch", "/menu/99", {"price": 10}),
    ("delete", "/menu/99", None),
    ("get", "/orders/99", None),
    ("get", "/orders/99/bill", None),
    ("patch", "/orders/99/status", {"status": "ready"}),
])
def test_missing_ids_return_404(client, method, url, body):
    r = getattr(client, method)(url, **({"json": body} if body else {}))
    assert r.status_code == 404
    assert "does not exist" in r.json()["detail"]


def test_order_with_unknown_menu_item_404(client):
    r = client.post("/orders", json={"items": [{"item_id": 7, "quantity": 1}]})
    assert r.status_code == 404


# ---------- invalid input ----------
@pytest.mark.parametrize("body", [
    {"name": "X", "price": -5},
    {"name": "X", "price": 0},
    {"name": "X", "price": 10.999},
    {"name": "   ", "price": 10},
    {"price": 10},
])
def test_invalid_menu_item_422(client, body):
    assert client.post("/menu", json=body).status_code == 422


@pytest.mark.parametrize("items", [
    [{"item_id": 1, "quantity": -1}],
    [{"item_id": 1, "quantity": 0}],
    [{"item_id": 1, "quantity": 1000}],
    [],
])
def test_invalid_order_422(client, items):
    add_item(client)
    assert client.post("/orders", json={"items": items}).status_code == 422


def test_unavailable_item_conflict(client):
    add_item(client, "Coffee", 40.0, available=False)
    r = client.post("/orders", json={"items": [{"item_id": 1, "quantity": 1}]})
    assert r.status_code == 409 and "unavailable" in r.json()["detail"]


def test_illegal_status_transition_409(client):
    add_item(client)
    client.post("/orders", json={"items": [{"item_id": 1, "quantity": 1}]})
    assert client.patch("/orders/1/status", json={"status": "completed"}).status_code == 409
    assert client.patch("/orders/1/status", json={"status": "nonsense"}).status_code == 422


# ---------- persistence ----------
def test_data_survives_restart(data_dir):
    first = TestClient(create_app(data_dir))
    add_item(first, "Dosa", 60.0)
    first.post("/orders", json={"items": [{"item_id": 1, "quantity": 2}]})
    del first  # "stop the app"

    second = TestClient(create_app(data_dir))  # "start it again" on the same files
    assert second.get("/menu").json()[0]["name"] == "Dosa"
    assert second.get("/orders/1").json()["total"] == 126.0
    # IDs keep counting, they do not restart at 1
    assert second.post("/menu", json={"name": "Tea", "price": 10}).json()["item_id"] == 2


def test_ids_not_reused_after_delete(client):
    add_item(client)
    client.delete("/menu/1")
    assert add_item(client, "Tea", 10.0)["item_id"] == 2


# ---------- file safety ----------
def test_missing_and_empty_files_are_initialised(data_dir):
    c = TestClient(create_app(data_dir))
    assert c.get("/menu").json() == []  # file did not exist
    (data_dir / "menu.json").write_text("   ")
    assert c.get("/menu").json() == []  # empty file


def test_corrupt_file_not_overwritten(data_dir):
    c = TestClient(create_app(data_dir))
    c.get("/menu")
    (data_dir / "menu.json").write_text('{"next_id": 2, "items": [BROKEN')
    r = c.post("/menu", json={"name": "Tea", "price": 10})
    assert r.status_code == 500 and "not valid JSON" in r.json()["detail"]
    assert "BROKEN" in (data_dir / "menu.json").read_text()  # records not silently erased


def test_no_temp_files_left_behind(client, data_dir):
    add_item(client)
    assert not list(data_dir.glob("*.tmp"))
    json.loads((data_dir / "menu.json").read_text())  # valid JSON on disk


# ---------- pure billing function ----------
def test_calculate_bill_rounding():
    # 33.33 * 3 = 99.99, no discount, tax 5.0 (4.9995 rounds half-up), total 104.99
    b = calculate_bill([(Decimal("33.33"), 3)])
    assert (b["subtotal"], b["tax"], b["total"]) == (99.99, 5.0, 104.99)


# ---------- PATCH strictness ----------
@pytest.mark.parametrize("body", [{}, {"price": None}, {"name": None}])
def test_empty_or_null_patch_422(client, body):
    add_item(client)
    assert client.patch("/menu/1", json=body).status_code == 422


# ---------- filtering ----------
def test_list_orders_filter_by_status(client):
    add_item(client)
    client.post("/orders", json={"items": [{"item_id": 1, "quantity": 1}]})
    client.post("/orders", json={"items": [{"item_id": 1, "quantity": 2}]})
    client.patch("/orders/2/status", json={"status": "preparing"})
    assert [o["order_id"] for o in client.get("/orders?status=preparing").json()] == [2]
    assert client.get("/orders?status=bogus").status_code == 422


# ---------- concurrency (threads inside ONE process only) ----------
def test_threaded_creates_do_not_lose_items(client):
    def worker(i):
        client.post("/menu", json={"name": f"item{i}", "price": 10})
    threads = [threading.Thread(target=worker, args=(i,)) for i in range(20)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    ids = [i["item_id"] for i in client.get("/menu").json()]
    assert sorted(ids) == list(range(1, 21))  # no lost writes, no duplicate IDs


# ---------- simple web page ----------
def test_home_page_served(client):
    r = client.get("/")
    assert r.status_code == 200 and "Smart Canteen" in r.text
