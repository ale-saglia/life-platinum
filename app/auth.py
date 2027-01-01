import hashlib
import json
import secrets
from collections import defaultdict, deque
from datetime import timedelta
from ipaddress import ip_address, ip_network
from threading import Lock
from time import monotonic
from typing import Annotated

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import APIKeyCookie, HTTPBearer
from sqlalchemy import delete, select

from app import config as cfg
from app import schemas as s
from app.db import transaction
from app.domain import DEFAULT_COLLECTION, Board, require, stamp
from app.models import Collection, Credential, Installation, User, now

router = APIRouter(prefix="/api/v1", tags=["Account"])
hasher = PasswordHasher()
dummy = hasher.hash(secrets.token_urlsafe())
# Attempts per minute. Users behind one proxy or home network share the total.
PER_LOGIN = 15
PER_IP = 60
attempts = defaultdict(deque)
lock = Lock()
cookie = "__Host-life" if cfg.SECURE else "life"
subjects = json.loads(cfg.SUBJECTS or "{}")
jwks = jwt.PyJWKClient(cfg.JWKS, timeout=5) if cfg.ISSUER else None


def client_ip(request):
    # Cloudflare sets CF-Connecting-IP and rejects public requests that supply it.
    # X-Forwarded-For is never read, since callers control its first entries.
    # Outside Render nothing vouches for either header.
    peer = request.client.host
    if not cfg.RENDER:
        return peer
    try:
        ip = ip_address(request.headers.get("cf-connecting-ip", ""))
    except ValueError:
        return peer
    # A single IPv6 client usually controls a whole /64.
    return str(ip if ip.version == 4 else ip_network((int(ip), 64), strict=False))


def throttle(request, login=""):
    ip = client_ip(request)
    # The total stops one client from getting a fresh allowance for every login.
    limits = {(ip, login.lower()): PER_LOGIN, (ip, None): PER_IP}
    with lock:
        t = monotonic()
        # Logins are caller-supplied, so drop expired buckets to bound memory.
        for old in [k for k, v in attempts.items() if v[-1] < t - 60]:
            del attempts[old]
        for key, limit in limits.items():
            # Do not create a bucket before the attempt is accepted.
            q = attempts.get(key, ())
            while q and q[0] < t - 60:
                q.popleft()
            require(len(q) < limit, "Troppi tentativi. Riprova tra un minuto", 429)
        for key in limits:
            attempts[key].append(t)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def verify(user, password):
    try:
        hasher.verify(user.password_hash if user else dummy, password)
    except VerifyMismatchError:
        raise HTTPException(401, "Credenziali non valide")
    require(user, "Credenziali non valide", 401)


def oauth(token):
    try:
        key = jwks.get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token,
            key.key,
            algorithms=["RS256"],
            audience=cfg.ORIGIN + "/mcp",
            issuer=cfg.ISSUER,
            options={"require": ["exp", "iat", "sub", "scope"]},
        )
        scopes = claims["scope"].split()
        require("life:read" in scopes, "Scope life:read richiesto", 403)
        return subjects[claims["sub"]], "write" if "life:write" in scopes else "read"
    except (jwt.PyJWTError, KeyError, ValueError, TypeError, AttributeError):
        raise HTTPException(401, "Accesso OAuth non valido")


def authenticate(db, token, session=False, write=False, mcp=False):
    require(token, "Autenticazione richiesta", 401)
    if mcp and jwks and not token.startswith("lp_"):
        owner, scope = oauth(token)
    else:
        stmt = select(Credential).where(
            Credential.digest == digest(token), Credential.expires_at > now()
        )
        cred = db.scalar(stmt)
        require(
            cred and (cred.scope == "session") == session, "Credenziali scadute o non valide", 401
        )
        owner, scope = cred.owner_id, cred.scope
    require(not write or scope != "read", "Token di sola lettura", 403)
    user = db.get(User, owner, with_for_update=write)
    require(user, "Account non disponibile", 401)
    return user


def bearer(headers):
    scheme, _, value = headers.get("authorization", "").partition(" ")
    return value if scheme.lower() == "bearer" else ""


def csrf(request):
    require(
        request.headers.get("x-life-csrf") == "1"
        and request.headers.get("origin", cfg.ORIGIN) == cfg.ORIGIN,
        "Origine o intestazione CSRF non valida",
        403,
    )


def current(
    request: Request,
    token: Annotated[object, Depends(HTTPBearer(auto_error=False))],
    session_cookie: Annotated[str | None, Depends(APIKeyCookie(name=cookie, auto_error=False))],
):
    session = "authorization" not in request.headers
    write = request.method != "GET"
    if session and write:
        csrf(request)
    with transaction(write) as db:
        user = authenticate(
            db, session_cookie if session else (token.credentials if token else ""), session, write
        )
        expected = request.headers.get("x-life-account")
        require(
            expected is None or expected == user.id, "Account cambiato. Ricarica la pagina.", 403
        )
        yield Board(db, user, "web" if session else "api")


Current = Annotated[Board, Depends(current, scope="function")]


def interactive(board: Current):
    require(board.source == "web", "Accedi dalla PWA", 403)
    return board


Web = Annotated[Board, Depends(interactive)]


def issue(db, user, name, scope, days):
    raw = "lp_" + secrets.token_urlsafe(32)
    db.add(
        Credential(
            owner_id=user.id,
            digest=digest(raw),
            scope=scope,
            name=name,
            expires_at=now() + timedelta(days=days),
        )
    )
    return raw


def login_response(db, user, response):
    token = issue(db, user, "Browser", "session", 30)
    response.set_cookie(
        cookie, token, max_age=30 * 86400, httponly=True, secure=cfg.SECURE, samesite="strict"
    )
    return Board(db, user, "web").profile()


def create(db, data, admin=False):
    user = User(
        login=data.login.lower(),
        display_name=data.display_name.strip(),
        admin=admin,
        password_hash=hasher.hash(data.password),
    )
    require(user.display_name, "Nome obbligatorio", 422)
    db.add(user)
    db.flush()
    db.add(Collection(owner_id=user.id, is_default=True, **DEFAULT_COLLECTION.model_dump()))
    db.flush()
    return user


@router.post("/setup")
def setup(request: Request, data: s.Setup, response: Response):
    csrf(request)
    # By IP only: varying the chosen login must not allow more guesses at the key.
    throttle(request)
    require(
        len(cfg.SETUP_KEY) >= 16
        and secrets.compare_digest(digest(data.setup_key), digest(cfg.SETUP_KEY)),
        "Codice di configurazione non valido",
        403,
    )
    with transaction(True) as db:
        require(not db.get(Installation, 1), "Configurazione già completata")
        db.add(Installation(id=1))
        return login_response(db, create(db, data, True), response)


@router.post("/login")
def login(request: Request, data: s.SignIn, response: Response):
    csrf(request)
    throttle(request, data.login)
    with transaction(True) as db:
        user = db.scalar(select(User).where(User.login == data.login.lower()).with_for_update())
        verify(user, data.password)
        db.execute(delete(Credential).where(Credential.expires_at <= now()))
        return login_response(db, user, response)


@router.get("/me")
def profile(b: Current) -> s.ProfileView:
    return b.profile()


@router.patch("/me")
def preferences(b: Web, data: s.Profile):
    for k, v in data.model_dump().items():
        setattr(b.user, k, v)
    return b.profile()


@router.post("/users")
def add_user(b: Web, data: s.Account):
    require(b.user.admin, "Richiesto amministratore", 403)
    return {"id": create(b.db, data).id}


@router.post("/logout")
def logout(b: Web, request: Request, response: Response):
    b.db.execute(
        delete(Credential).where(
            Credential.owner_id == b.owner, Credential.digest == digest(request.cookies[cookie])
        )
    )
    response.delete_cookie(cookie, secure=cfg.SECURE)
    return {"ok": True}


@router.post("/password")
def change_password(b: Web, data: s.Password, request: Request):
    throttle(request, b.user.login)
    verify(b.user, data.password)
    b.user.password_hash = hasher.hash(data.new_password)
    b.db.execute(delete(Credential).where(Credential.owner_id == b.owner))
    return {"ok": True}


@router.get("/credentials")
def credentials(b: Web, request: Request):
    return [
        {
            "id": c.id,
            "name": c.name,
            "scope": c.scope,
            "expires_at": stamp(c.expires_at),
            "current": c.digest == digest(request.cookies[cookie]),
        }
        for c in b.db.scalars(b.query(Credential).where(Credential.expires_at > now()))
    ]


@router.post("/tokens")
def token(b: Web, data: s.Token):
    return {"token": issue(b.db, b.user, data.name, data.scope, data.days)}


@router.delete("/credentials/{id}")
def revoke(b: Web, id: str):
    b.db.delete(b.owned(Credential, id))
    return {"ok": True}


@router.delete("/me")
def remove(b: Web, data: s.Delete, request: Request):
    throttle(request, b.user.login)
    verify(b.user, data.password)
    b.db.delete(b.user)
    return {"ok": True}
