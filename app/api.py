from typing import Annotated

from fastapi import APIRouter, Query, Response

from app import schemas as s
from app.auth import Current, Web
from app.domain import trophy
from app.models import Achievement, Collection
from app.portability import Backup, export_data, restore

router = APIRouter(prefix="/api/v1", tags=["Bacheca"])


@router.get("/collections")
def list_collections(b: Current, filters: Annotated[s.CollectionsFilter, Query()]):
    return b.collections(filters)


@router.get("/collections/{id}")
def collection(b: Current, id: str):
    return b.collection(b.owned(Collection, id))


@router.post("/collections", status_code=201)
def create_collection(b: Current, data: s.CollectionData):
    return b.save_collection(data)


@router.patch("/collections/{id}")
def update_collection(b: Current, id: str, data: s.CollectionPatch):
    return b.save_collection(data, id)


@router.get("/achievements")
def list_achievements(b: Current, filters: Annotated[s.Filters, Query()]):
    return b.achievements(filters)


@router.get("/achievements/{id}")
def achievement(b: Current, id: str):
    return trophy(b.owned(Achievement, id))


@router.get("/achievements/{id}/manage")
def manage(b: Web, id: str):
    """Solo sessione interattiva. Rivela eventuali segreti."""
    return trophy(b.owned(Achievement, id), True)


@router.post("/achievements", status_code=201)
def create_achievement(b: Current, data: s.Trophy):
    return b.save_achievement(data)


@router.patch("/achievements/{id}")
def update_achievement(b: Current, id: str, data: s.TrophyPatch):
    return b.save_achievement(data, id)


@router.post("/achievements/{id}/progress")
def progress(b: Current, id: str, data: s.Progress):
    return b.record(id, data)


@router.post("/achievements/{id}/unlock")
def unlock(b: Current, id: str, data: s.Unlock):
    return b.record(id, data)


@router.post("/achievements/{id}/corrections")
def correct(b: Current, id: str, data: s.Correction):
    return b.record(id, data)


@router.get("/history")
def history(b: Current, filters: Annotated[s.HistoryFilter, Query()]):
    return b.history(filters)


@router.get("/stats")
def stats(b: Current):
    return b.stats()


@router.get("/export")
def export(b: Web, response: Response) -> Backup:
    """Esportazione privata, include i dati segreti."""
    response.headers["Content-Disposition"] = 'attachment; filename="life-platinum.json"'
    return export_data(b)


@router.post("/import")
def load(b: Web, data: Backup):
    return restore(b, data)
