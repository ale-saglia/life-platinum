import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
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
            return await JSONResponse({"detail": "Host non valido"}, 400)(scope, receive, send)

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
                    return await JSONResponse({"detail": "Richiesta troppo grande"}, 413)(
                        scope, receive, secured
                    )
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
    version="0.1.0",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    description="Bearer personale per la bacheca, oppure cookie HttpOnly con X-Life-CSRF: 1 sulle mutazioni. Gestione account, segreti e backup solo via sessione.",
)
app.add_middleware(Guard)


@app.exception_handler(IntegrityError)
async def conflict(request: Request, exc):
    return JSONResponse({"detail": "Valore duplicato o riferimento non valido"}, 409)


@app.exception_handler(RequestValidationError)
@app.exception_handler(ValidationError)
async def invalid(request: Request, exc):
    error = exc.errors()[0]
    loc = ".".join(map(str, error["loc"]))
    msg = error["msg"] if error["type"] == "value_error" else "Controlla i dati inseriti"
    return JSONResponse({"detail": f"{loc} · {msg}"}, 422)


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
