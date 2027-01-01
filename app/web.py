from datetime import datetime
from typing import get_args
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app import auth, config
from app import schemas as s
from app.db import transaction
from app.domain import Board, trophy
from app.models import Achievement, Collection, Credential, Installation
from app.offline import revision

router = APIRouter(include_in_schema=False)
templates = Jinja2Templates(directory="app/templates")
templates.env.globals.update(
    rarity={"bronze": "Bronzo", "silver": "Argento", "gold": "Oro", "platinum": "Platino"},
    states={"locked": "Bloccato", "in_progress": "In corso", "unlocked": "Sbloccato"},
    events={
        "progress": "Progresso",
        "unlock": "Sblocco",
        "platinum": "Platino",
        "correction": "Correzione",
    },
    icons=dict(
        zip(
            get_args(s.Icon),
            ["Stella", "Vetta", "Musica", "Bussola", "Cuore", "Fulmine", "Coppa", "Luna"],
            strict=True,
        )
    ),
    nav={
        "/": "Bacheca",
        "/collections": "Collezioni",
        "/achievements": "Trofei",
        "/history": "Diario",
        "/settings": "Profilo",
    },
)


@router.get("/sw.js")
def worker():
    return FileResponse("app/static/sw.js", media_type="text/javascript")


@router.get("/offline")
def offline_page(request: Request):
    # This shell is precached. Never render account information here.
    return templates.TemplateResponse(
        request,
        "offline.html",
        {"shell": True, "q": {}, "a": None, "collection": None, "groups": []},
    )


@router.get("/login")
def login(request: Request):
    with transaction() as db:
        return templates.TemplateResponse(
            request,
            "login.html",
            {"setup": not db.get(Installation, 1), "configured": len(config.SETUP_KEY) >= 16},
        )


@router.get("/")
@router.get("/collections")
@router.get("/collections/new")
@router.get("/collections/{id}/edit")
@router.get("/achievements")
@router.get("/achievements/{id}")
@router.get("/achievements/new")
@router.get("/achievements/{id}/edit")
@router.get("/history")
@router.get("/settings")
def page(request: Request):
    path = request.url.path
    q = {k: v for k, v in request.query_params.items() if v}
    id = request.path_params.get("id")
    with transaction() as db:
        try:
            user = auth.authenticate(db, request.cookies.get(auth.cookie), session=True)
        except HTTPException:
            return RedirectResponse("/login", 303)
        b = Board(db, user, "web")

        def local(ts):
            if isinstance(ts, str):
                ts = datetime.fromisoformat(ts)
            return (
                ts.replace(tzinfo=ZoneInfo("UTC"))
                .astimezone(ZoneInfo(user.timezone))
                .strftime("%d/%m/%Y · %H:%M")
            )

        ctx = {
            "me": b.profile(),
            "today": b.today(),
            "local": local,
            "path": path,
            "q": q,
            "active": "/" + path.split("/")[1],
            "mcp": config.MCP_ENABLED,
            "origin": config.ORIGIN,
            "collection": None,
            "a": None,
        }
        if path == "/":
            ctx.update(
                stats=b.stats(),
                groups=b.collections(s.CollectionsFilter(limit=3))["items"],
                recent=b.history(s.HistoryFilter(limit=4, unlocks_only=True))["items"],
                upcoming=b.achievements(s.Filters(limit=3, status="in_progress"))["items"],
            )
            if not ctx["upcoming"]:
                ctx["upcoming"] = [
                    a
                    for a in b.achievements(s.Filters(status="locked"))["items"]
                    if a["rarity"] != "platinum"
                ][:3]
            view = "dashboard"
        elif path == "/collections":
            ctx.update(page=b.collections(s.CollectionsFilter(**q)), stats=b.stats())
            view = "collections"
        elif path.startswith("/collections/"):
            if id:
                group = b.owned(Collection, id)
                ctx.update(collection=b.collection(group), revision=revision(group))
            view = "collection_form"
        elif path == "/history":
            ctx.update(page=b.history(s.HistoryFilter(**q)))
            view = "history"
        elif path == "/settings":
            ctx.update(
                credentials=list(
                    db.scalars(
                        b.query(Credential)
                        .where(Credential.expires_at > auth.now())
                        .order_by(Credential.created_at.desc())
                    )
                ),
                current=auth.digest(request.cookies[auth.cookie]),
            )
            view = "settings"
        else:
            ctx.update(groups=list(db.scalars(b.query(Collection).order_by(Collection.name))))
            if path == "/achievements":
                f = s.Filters(**q)
                ctx.update(page=b.achievements(f), stats=b.stats())
                if f.collection_id:
                    ctx.update(collection=b.collection(b.owned(Collection, f.collection_id)))
                view = "achievements"
            else:
                view = "achievement_form"
                if id:
                    edit = path.endswith("/edit")
                    item = b.owned(Achievement, id)
                    ctx["revision"] = revision(item)
                    a = trophy(item, edit)
                    ctx.update(
                        a=a, collection=b.collection(b.owned(Collection, a["collection_id"]))
                    )
                    if not edit:
                        ctx.update(
                            recent=b.history(s.HistoryFilter(achievement_id=id, limit=10))["items"]
                        )
                        view = "detail"
        return templates.TemplateResponse(request, view + ".html", ctx)
