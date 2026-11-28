"""Build the FastAPI application and expose the browser UI.

This module creates the shared service and storage instances used by every
request, registers HTTP routes and error handlers, and serves the static page.
Run it with: uvicorn canteen.main:app --app-dir src
"""
import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse

from .routes import menu_router, order_router
from .services import CanteenService, ConflictError, NotFoundError
from .storage import JsonStore, StorageError

DEFAULT_DATA_DIR = Path(__file__).resolve().parents[2] / "data"


def create_app(data_dir=None) -> FastAPI:
    """Create a configured app, optionally using a custom JSON data directory."""
    data_dir = Path(data_dir or os.environ.get("CANTEEN_DATA_DIR", DEFAULT_DATA_DIR))
    app = FastAPI(title="Smart Canteen",
                  description="Canteen menu, ordering, billing, and order status management.",
                  version="1.0.0")
    app.state.service = CanteenService(
        JsonStore(data_dir / "menu.json", {"next_id": 1, "items": []}),
        JsonStore(data_dir / "orders.json", {"next_id": 1, "orders": []}),
    )

    @app.exception_handler(NotFoundError)
    async def _404(_: Request, exc: NotFoundError):
        """Convert a missing menu item or order into an HTTP 404 response."""
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(ConflictError)
    async def _409(_: Request, exc: ConflictError):
        """Convert unavailable items or invalid status moves into HTTP 409 responses."""
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    @app.exception_handler(StorageError)
    async def _500(_: Request, exc: StorageError):
        """Return a clear HTTP 500 response when JSON storage fails."""
        return JSONResponse(status_code=500, content={"detail": f"Storage problem: {exc}"})

    app.include_router(menu_router)
    app.include_router(order_router)
    @app.get("/", include_in_schema=False)
    def home():
        """Serve the browser-based Smart Canteen interface."""
        return FileResponse(Path(__file__).parent / "static" / "index.html")

    return app


# Create the module-level app object used by Uvicorn.
app = create_app()
