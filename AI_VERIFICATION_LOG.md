# AI Verification Log - Case Study 02: Smart Canteen Ordering and Billing API

**Environment checked:** Python 3.14.6, fastapi 0.165.0, pydantic 2.14.4 (first line of `docs/verification_evidence.txt`, produced by `python scripts/verify_claims.py` on my machine).
**Date sources checked:** 28 November 2026.
**How the checks were done:** (1) I ran `scripts/verify_claims.py`, which tests each claim against the installed packages and PyPI. (2) I looked up each claim in official documentation or a primary source (listed below). A search snippet or an AI answer was not accepted as proof on its own.

## Sources checked
- [x] FastAPI, Response Status Code: https://fastapi.tiangolo.com/tutorial/response-status-code/ - says `status_code` is a parameter of the decorator method (`get`, `post`, ...), accepts a number or `http.HTTPStatus`, and that 201 "Created" is commonly used after creating a new record.
- [x] FastAPI, Testing: https://fastapi.tiangolo.com/tutorial/testing/ - `TestClient` wraps the FastAPI app and is used with pytest; `httpx` must be installed first.
- [x] FastAPI, Response Model: https://fastapi.tiangolo.com/tutorial/response-model/ - lists `response_model`, `response_model_exclude_unset`, `_exclude_defaults`, `_exclude_none`, `_include`, `_exclude`, `_by_alias`. No `autobill` option exists.
- [x] Pydantic, Computed fields: https://docs.pydantic.dev/2.3/usage/computed_fields - the real feature is `@computed_field` (applied to a `@property`) from `pydantic`.
- [x] RFC 9110, section 15.3.2 "201 Created": https://www.rfc-editor.org/rfc/rfc9110.html#name-201-created - request fulfilled and one or more new resources created. Nothing about payment.
- [x] IANA HTTP Status Code Registry: https://www.iana.org/assignments/http-status-codes/http-status-codes.xhtml - 208 is "Already Reported", **209-225 are "Unassigned"**, 226 is "IM Used" (registry last updated 2025-09-15).
- [x] Python docs, `http.HTTPStatus`: https://docs.python.org/3/library/http.html - maps 201 to `CREATED` (RFC 9110 section 15.3.2); no 209 member.
- [x] PyPI JSON API for the package name: https://pypi.org/pypi/fastapi-jsonvault/json - returned HTTP 404; control package `fastapi` returned HTTP 200 (see `docs/verification_evidence.txt`).

## Claim table

| # | Claim (exact wording from the brief) | Source of claim | Evidence checked | Finding | Correction / action taken |
|---|---|---|---|---|---|
| 1 | "FastAPI supports the decorator `@app.autosave_json()`." | Tutorial named in the case brief | FastAPI Response Status Code page (decorators are the route methods `get`, `post`, etc.); `hasattr(FastAPI, "autosave_json")` -> False | **Fictional** | Wrote my own `JsonStore` in `storage.py` (load, validate, safe save with temp file + `os.replace`). |
| 2 | "Pydantic ships a built-in `PydanticMagicInvoice` model." | Tutorial | Pydantic docs (models are user-defined `BaseModel` subclasses); `hasattr(pydantic, "PydanticMagicInvoice")` -> False | **Fictional** | Defined my own `Order`, `OrderLineOut` and `Bill` models in `models.py`. |
| 3 | "HTTP 209, 'Order Persisted' is the standard success code for a create operation." | Tutorial | IANA registry: 209-225 Unassigned; `http.HTTPStatus(209)` -> ValueError (not a valid HTTPStatus); RFC 9110 section 15.3.2; FastAPI Response Status Code page | **Incorrect** | The standard create code is **201 Created**, and I return 201 from `POST /menu` and `POST /orders`. The true part: a 2xx code signals success, so choosing a 2xx for creation is right. |
| 4 | "FastAPI's `response_model_autobill=True` option calculates bills automatically." | Tutorial | FastAPI Response Model page; `inspect.signature(APIRouter.get)` shows only `response_model`, `response_model_include`, `response_model_exclude`, `response_model_by_alias`, `response_model_exclude_unset`, `response_model_exclude_defaults`, `response_model_exclude_none` | **Fictional** | Billing is my own pure function `calculate_bill()` in `services.py` (subtotal, 10% discount at 200 or more, 5% tax on the discounted amount). `response_model` only validates and filters output. |
| 5 | "Pydantic offers a `@computed_total` decorator for derived price fields." | Tutorial | Pydantic Computed fields page; `hasattr(pydantic, "computed_total")` -> False, `hasattr(pydantic, "computed_field")` -> True | **Partly correct** (fictional name, real idea) | The real feature is `@computed_field` (with `@property`). I did not use it: totals are calculated once by the service and stored in the order, so old bills stay unchanged if prices change later. |
| 6 | "The `fastapi-jsonvault` package gives 'transaction-safe' concurrent JSON writes." | Tutorial | PyPI JSON API for `fastapi-jsonvault` -> HTTP 404; control `fastapi` -> HTTP 200 | **Unsupported** (no such package found on PyPI) | Not used. I use a `threading.RLock` plus temp file plus `os.replace`, and document its limits (the lock covers one process only; see README "Known limitations"). |
| 7 | "Returning HTTP 201 means the payment has been completed." | Tutorial | RFC 9110 section 15.3.2 (201 = request fulfilled, new resource created); FastAPI Response Status Code page (201 is used after creating a new record) | **Incorrect** | 201 only means "the order record was created". Payment is not implemented; every bill carries `payment_status: SIMULATED`. |
| 8 | "`TestClient` can be used to test routes without starting a server." | Tutorial | FastAPI Testing page (create `TestClient(app)`, call it like `httpx`, run with pytest; needs `httpx`); `from fastapi.testclient import TestClient` works on my machine; my 36 tests pass with no uvicorn running | **Verified** | Used in `tests/test_application.py`. Nuance: it calls the app in-process, so it does not test real networking, uvicorn or two separate processes writing at once. |

## Which claims were partly true (for the viva)
- **#3:** wrong number (209) but right idea: use a 2xx code, and the correct one is 201.
- **#5:** there is no `@computed_total`, but Pydantic v2 really has `@computed_field`.
- **#7:** 201 is a real and correct code for creation, but it says nothing about payment.
- **#8:** true, with the nuance that no network server is involved.

## Limits of this verification
- Checks #1, #2, #4, #5 and #6 combine a local test on my installed versions with documentation. A claim that fails on fastapi 0.165.0 / pydantic 2.14.4 could in theory exist in another version, but none of the tutorial's names appear in the documentation of any version I read.
- The IANA registry changes over time. My finding for #3 is based on the registry as read on 28 November 2026.

## Note on AI assistance
I used an AI assistant (Claude) for brainstorming, drafting code and documentation, and code review, and to help locate the documentation pages above. I ran the application and the 36 tests myself, ran `scripts/verify_claims.py` on my own machine, and I am able to explain every function, route and test. I did not accept the AI's wording as proof of any claim: each finding rests on the installed packages or on the official source listed above.
