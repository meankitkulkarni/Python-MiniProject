"""Re-checks the tutorial claims on YOUR machine and writes docs/verification_evidence.txt.
Run from the project root:  python scripts/verify_claims.py
(The PyPI check needs internet; if offline it says so instead of guessing.)"""
import http
import inspect
import platform
import sys
import urllib.error
import urllib.request
from importlib.metadata import version
from pathlib import Path

import fastapi
import pydantic
from fastapi import APIRouter, FastAPI

lines = [f"python {platform.python_version()} | fastapi {version('fastapi')} | pydantic {version('pydantic')}"]
lines.append(f"FastAPI has autosave_json: {hasattr(FastAPI, 'autosave_json')}")
lines.append(f"pydantic has PydanticMagicInvoice: {hasattr(pydantic, 'PydanticMagicInvoice')}")
lines.append(f"pydantic has computed_total: {hasattr(pydantic, 'computed_total')}")
lines.append(f"pydantic has computed_field (real): {hasattr(pydantic, 'computed_field')}")
params = inspect.signature(APIRouter.get).parameters
lines.append(f"'response_model_autobill' in APIRouter.get params: {'response_model_autobill' in params}")
lines.append(f"real response_model_* options: {[p for p in params if p.startswith('response_model')]}")
for code in (209, 201):
    try:
        lines.append(f"http.HTTPStatus({code}) -> {http.HTTPStatus(code).phrase}")
    except ValueError as exc:
        lines.append(f"http.HTTPStatus({code}) -> ValueError: {exc}")
try:
    from fastapi.testclient import TestClient  # noqa: F401
    lines.append("fastapi.testclient.TestClient exists: True")
except ImportError as exc:
    lines.append(f"fastapi.testclient.TestClient import failed: {exc}")

def pypi_status(name):
    try:
        with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/json", timeout=10) as r:
            return f"HTTP {r.status}"
    except urllib.error.HTTPError as exc:
        return f"HTTP {exc.code}"
    except OSError as exc:
        return f"could not check (offline?): {exc}"

lines.append(f"PyPI fastapi-jsonvault: {pypi_status('fastapi-jsonvault')}")
lines.append(f"PyPI control (fastapi): {pypi_status('fastapi')}")

out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "docs" / "verification_evidence.txt"
out.write_text("\n".join(lines) + "\n", encoding="utf-8")
print("\n".join(lines))
print(f"\nSaved to {out}")
