import os
from urllib.parse import urlsplit

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///life.db").replace(
    "postgresql://", "postgresql+psycopg://", 1
)
ORIGIN = os.getenv("PUBLIC_URL", "http://localhost:8000").rstrip("/")
HOST = urlsplit(ORIGIN).netloc
SECURE = ORIGIN.startswith("https://")
if (
    not HOST
    or urlsplit(ORIGIN).path
    or (
        not SECURE
        and (
            urlsplit(ORIGIN).hostname not in ("localhost", "127.0.0.1")
            or not ORIGIN.startswith("http://")
        )
    )
):
    raise ValueError("PUBLIC_URL richiede HTTPS o localhost HTTP, senza percorsi")
# Set by Render itself. Its public traffic always enters through Cloudflare.
RENDER = os.getenv("RENDER", "").lower() == "true"
SETUP_KEY = os.getenv("SETUP_KEY", "")
MCP_ENABLED = os.getenv("MCP_ENABLED", "false").lower() == "true"
ISSUER = os.getenv("OAUTH_ISSUER", "")
JWKS = os.getenv("OAUTH_JWKS_URL", "")
SUBJECTS = os.getenv("OAUTH_SUBJECTS", "{}")
if ISSUER and not (SECURE and ISSUER.startswith("https://") and JWKS.startswith("https://")):
    raise ValueError("OAuth richiede URL HTTPS per app, issuer e JWKS")
