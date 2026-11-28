# Smart Canteen Ordering and Billing API

Smart campus canteen application: view menu, place orders, update order status, and generate bills.
Data is stored in local JSON files. **No real payments are processed** (bills are marked `SIMULATED`).

## Problem statement
A campus canteen records orders by hand, so prices, totals and order status are error-prone. This project is a small API (teaching prototype, local JSON storage, simulated payments only) for viewing the menu, creating orders, updating order status and retrieving bills.

## Dependencies
Python 3.10+ and the packages in `requirements.txt`: `fastapi` (web framework, brings `pydantic` and `starlette`), `uvicorn` (server), `httpx` (needed by `TestClient`), `pytest` (tests). Nothing else is required.

## Features
- Menu CRUD (id, name, price, availability) with validation (positive price, max 2 decimals, non-empty name).
- Orders: create, read (single/list, filter by status), update status, get bill.
- Quantity must be 1-100; negative/zero quantities are rejected (422).
- PATCH on a menu item must change at least one field; `{}` or `null` values are rejected (422).
- Prices are copied into the order when it is placed, so later menu edits never change old bills.
- Safe writes: temp file + `os.replace`, thread lock, corrupt files are never overwritten.
- 36 automated tests (success, missing IDs, invalid input, persistence after restart, file safety).

## Who provides what
| Provided by FastAPI / Pydantic | Written by me |
|---|---|
| Routing, `/docs` UI, JSON parsing, validation machinery, `TestClient` | Request/response models and their rules, pricing rule, status workflow, JSON storage, error mapping, tests |

## Project layout
```
case-study-02/
├── README.md, AI_VERIFICATION_LOG.md, SUBMISSION_CHECKLIST.md, requirements.txt, pytest.ini
├── data/     menu.json, orders.json (sample data), sample_requests.json (sample input bodies)
├── src/canteen/
│   ├── main.py       app factory + error handlers
│   ├── routes.py     HTTP only
│   ├── models.py     Pydantic request/response models
│   ├── services.py   business logic (pricing, status workflow)
│   ├── storage.py    JSON files (safe writes)
│   └── static/index.html   simple web screen served at "/"
├── tests/    test_application.py
├── docs/     sample_output.txt (route demo + restart), verification_evidence.txt,
│             VIVA_AND_DEMO_NOTES.md, screenshots/
└── scripts/  verify_claims.py (re-creates verification_evidence.txt on your machine)
```

## Route demonstration
Real recorded run (including a server stop/start): `docs/sample_output.txt`. Screenshots: `docs/screenshots/`. Sample input bodies: `data/sample_requests.json`.

## Screenshots

### Place order

![Place order screen](docs/screenshots/Screenshot%202026-11-28%20at%2011.08.26%E2%80%AFAM.png)

### Track orders

![Track orders screen](docs/screenshots/Screenshot%202026-11-28%20at%2011.08.35%E2%80%AFAM.png)

### Manage menu

![Manage menu screen](docs/screenshots/Screenshot%202026-11-28%20at%2011.08.45%E2%80%AFAM.png)

## Setup and run
Requires Python 3.10+ (tested on 3.12).
```bash
# 1. create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate        # macOS/Linux
.venv\Scripts\activate           # Windows (PowerShell / cmd)

# 2. install dependencies
pip install -r requirements.txt

# 3. start the API (from the project root)
uvicorn canteen.main:app --app-dir src --reload
```
Open http://127.0.0.1:8000/ for the simple canteen screen (place orders, track orders, manage menu), or http://127.0.0.1:8000/docs for the developer route tester. Use another data folder with `CANTEEN_DATA_DIR=/path` (Windows: `set CANTEEN_DATA_DIR=C:\path`).
Stop the server with Ctrl+C; start it again and your orders are still there (data lives in `data/*.json`).

## Run tests
```bash
python -m pytest -q
```

## Routes and status codes
| Route | Purpose | Success | Errors |
|---|---|---|---|
| GET /menu, GET /menu/{id} | read menu | 200 | 404 |
| POST /menu | create item | 201 | 422 |
| PATCH /menu/{id} | partial update | 200 | 404, 422 |
| DELETE /menu/{id} | delete item | 204 | 404 |
| POST /orders | create order | 201 | 404 unknown item, 409 unavailable item, 422 |
| GET /orders, GET /orders/{id} | read orders | 200 | 404 |
| PATCH /orders/{id}/status | change status | 200 | 404, 409 illegal move, 422 |
| GET /orders/{id}/bill | bill | 200 | 404 |

Any storage problem returns 500 with a clear message.

## Billing rule (project-defined)
- subtotal = sum(unit price x quantity)
- discount = 10% of subtotal if subtotal >= 200.00, else 0
- tax = 5% of (subtotal - discount)
- total = subtotal - discount + tax, rounded half-up to 2 decimals (`Decimal` is used for the maths)

Example: 2 x Veg Thali (90) + 1 x Masala Dosa (60) -> 240.00 - 24.00 + 10.80 = **226.80**.

## Order status workflow
placed -> preparing -> ready -> completed; placed/preparing -> cancelled. Everything else returns 409.

## Limitations of JSON-file persistence (simultaneous writers)
1. Read-modify-write race: two processes load the same file, both change it, and the last save silently drops the other's change. My lock only protects threads inside one process.
2. `os.replace` protects against half-written files, not against lost updates, and atomicity depends on OS/filesystem (e.g. network drives).
3. The whole file is rewritten on every change: slow as data grows and one bad write affects all records.
4. No transactions, no history/backup, no authentication. A real system needs a database (e.g. SQLite/PostgreSQL).
Also: prices are stored as JSON floats (money maths uses `Decimal`), and `uvicorn --workers N` is unsafe with this storage.

## Known limitations
No payments, no users/roles, no order editing after creation, no pagination.

## Re-checking the AI claims yourself
```bash
python scripts/verify_claims.py
```
This rewrites `docs/verification_evidence.txt` with your own Python/package versions and live results.

## AI Verification Log
See `AI_VERIFICATION_LOG.md`.
