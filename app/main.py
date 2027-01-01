import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from starlette.datastructures import Headers, MutableHeaders

from app import api, auth, mcp, offline, web
from app import config as cfg
from app.db import transaction
from app.i18n import CATALOGS, language

logging.getLogger("mcp").setLevel(logging.CRITICAL)


@asynccontextmanager
async def lifespan(app):
    async with mcp.server.session_manager.run():
        yield


class Guard:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        if Headers(scope=scope).get("host") != cfg.HOST and scope["path"] != "/health":
            return await problem(Request(scope), "invalidHost", 400)(scope, receive, send)

        async def secured(message):
            if message["type"] == "http.response.start":
                h = MutableHeaders(scope=message)
                h["Cache-Control"] = "no-store"
                h["X-Life-Platinum"] = "1"
                h["X-Content-Type-Options"] = "nosniff"
                h["Referrer-Policy"] = "no-referrer"
                h["Content-Security-Policy"] = (
                    "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'"
                )
            await send(message)

        if scope["method"] in {"POST", "PUT", "PATCH", "DELETE"}:
            limit = (
                16 * 1024 * 1024
                if scope["path"] in {"/api/v1/import", "/api/v1/import/goals"}
                else 128 * 1024
            )
            body = bytearray()
            while True:
                msg = await receive()
                if msg["type"] == "http.disconnect":
                    return
                body.extend(msg.get("body", b""))
                if len(body) > limit:
                    return await problem(Request(scope), "tooLarge", 413)(scope, receive, secured)
                if not msg.get("more_body"):
                    break
            original = receive
            pending = True

            async def replay():
                nonlocal pending
                if not pending:
                    return await original()
                pending = False
                return {"type": "http.request", "body": bytes(body), "more_body": False}

            receive = replay
        await self.app(scope, receive, secured)


app = FastAPI(
    title="Life Platinum",
    version="0.2.0",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    description="Use a personal bearer token or a session cookie with X-Life-CSRF: 1 for writes. Account management, secret editing and backups require a browser session.",
)
app.add_middleware(Guard)


def problem(request, code, status, field=None):
    t = CATALOGS[language(request)]
    detail = t.get(code, t["invalid"])
    if field and field in t:
        detail = f"{t[field]} · {detail}"
    return JSONResponse({"detail": detail, "code": code}, status)


@app.exception_handler(HTTPException)
async def failed(request: Request, exc):
    return problem(request, exc.detail, exc.status_code)


@app.exception_handler(IntegrityError)
async def conflict(request: Request, exc):
    return problem(request, "duplicate", 409)


@app.exception_handler(RequestValidationError)
@app.exception_handler(ValidationError)
async def invalid(request: Request, exc):
    error = exc.errors()[0]
    field = error["loc"][-1] if error["loc"] else None
    code = str(error.get("ctx", {}).get("error", "invalid"))
    return problem(request, code if code in CATALOGS["en"] else "invalid", 422, field)


@app.get("/health", include_in_schema=False)
async def health():
    """Liveness only. Frequent infrastructure probes must not wake PostgreSQL."""
    return {"ok": True}


@app.get("/ready", include_in_schema=False)
def ready():
    """On-demand database connectivity and schema check."""
    try:
        with transaction() as db:
            db.execute(text("SELECT 1 FROM installation LIMIT 1"))
            db.execute(text("SELECT 1 FROM sync_receipts LIMIT 1"))
    except SQLAlchemyError:
        return JSONResponse({"ok": False}, status_code=503)
    return {"ok": True}


if cfg.ISSUER and cfg.MCP_ENABLED:

    @app.get("/.well-known/oauth-protected-resource", include_in_schema=False)
    def metadata():
        return {
            "resource": cfg.ORIGIN + "/mcp",
            "authorization_servers": [cfg.ISSUER],
            "scopes_supported": ["life:read", "life:write"],
        }


app.include_router(auth.router)
app.include_router(api.router)
app.include_router(offline.router)
app.include_router(web.router)
app.mount("/static", StaticFiles(directory="app/static"))
app.mount("/", mcp.gateway)
