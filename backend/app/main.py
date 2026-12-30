import logging
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from . import auth, chat, ledger, media, membership, planning, reports
from .config import ORIGINS, PUBLIC
from .db import Sessions
from .runtime import client

app = FastAPI(
    title="TripLedger",
    version="1.1.0",
    openapi_url=None if PUBLIC else "/openapi.json",
    description="Private itineraries and expense records. No payment processing.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Content-Type"],
)
for service in (auth, planning, ledger, chat, media, reports, membership):
    app.include_router(service.router)


@app.middleware("http")
async def boundary(request: Request, call_next):
    if request.method in ("POST", "PUT", "DELETE", "PATCH"):
        origin = request.headers.get("origin")
        if (origin and origin not in ORIGINS) or request.headers.get(
            "sec-fetch-site"
        ) == "cross-site":
            return JSONResponse({"detail": "Unsupported origin"}, 403)
        size = request.headers.get(
            "content-length", "0" if request.method == "DELETE" else ""
        )
        if not size.isdigit():
            return JSONResponse({"detail": "Content length required"}, 411)
        if int(size) > (
            42 * 1024**2 if request.url.path.endswith("/media") else 128 * 1024
        ):
            return JSONResponse({"detail": "Request too large"}, 413)
    request_id = uuid4().hex
    start = perf_counter()
    response = await call_next(request)
    elapsed = round((perf_counter() - start) * 1000)
    response.headers["X-Request-ID"] = request_id
    response.headers["Server-Timing"] = f"api;dur={elapsed}"
    if response.status_code >= 500 or elapsed > 1500:
        route = getattr(request.scope.get("route"), "path", "unknown")
        logging.getLogger(__name__).warning(
            "request=%s method=%s route=%s status=%s elapsed_ms=%s",
            request_id,
            request.method,
            route,
            response.status_code,
            elapsed,
        )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["X-Frame-Options"] = "DENY"
    return response


@app.exception_handler(RequestValidationError)
def bad_input(request, exc):
    err = exc.errors()[0]
    return JSONResponse({"detail": str(err["loc"][-1]) + ": " + err["msg"]}, 422)


@app.exception_handler(IntegrityError)
def conflict(request, exc):
    return JSONResponse({"detail": "The record conflicts with an existing entry"}, 409)


@app.get("/api/health")
def health():
    with Sessions() as db:
        db.execute(text("SELECT version_num FROM alembic_version")).one()
    if client:
        client.ping()
    return {"status": "ok"}
