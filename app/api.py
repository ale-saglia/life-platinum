from typing import Annotated

from fastapi import APIRouter, Query, Response

from app import schemas as s
from app.auth import Current, Web
from app.domain import trophy
from app.models import Achievement, Collection
from app.portability import Backup, Goals, export_data, export_goals, import_goals, restore

router = APIRouter(prefix="/api/v1", tags=["Bacheca"])


@router.get("/collections")
def list_collections(
    b: Current, filters: Annotated[s.CollectionsFilter, Query()]
) -> s.Results[s.CollectionView]:
    return b.collections(filters)


@router.get("/collections/{id}")
def collection(b: Current, id: str) -> s.CollectionView:
    return b.collection(b.owned(Collection, id))


@router.post("/collections", status_code=201)
def create_collection(b: Current, data: s.CollectionData) -> s.CollectionView:
    return b.save_collection(data)


@router.patch("/collections/{id}")
def update_collection(b: Current, id: str, data: s.CollectionPatch) -> s.CollectionView:
    return b.save_collection(data, id)


@router.get("/achievements")
def list_achievements(
    b: Current, filters: Annotated[s.Filters, Query()]
) -> s.Results[s.TrophyView]:
    return b.achievements(filters)


@router.get("/achievements/{id}")
def achievement(b: Current, id: str) -> s.TrophyView:
    return trophy(b.owned(Achievement, id))


@router.get("/achievements/{id}/manage")
def manage(b: Web, id: str) -> s.TrophyView:
    """Solo sessione interattiva. Rivela eventuali segreti."""
    return trophy(b.owned(Achievement, id), True)


@router.post("/achievements", status_code=201)
def create_achievement(b: Current, data: s.NewTrophy) -> s.TrophyView:
    return b.save_achievement(data)


@router.patch("/achievements/{id}")
def update_achievement(b: Current, id: str, data: s.TrophyPatch) -> s.TrophyView:
    return b.save_achievement(data, id)


@router.post("/achievements/{id}/progress")
def progress(b: Current, id: str, data: s.Progress) -> s.TrophyView:
    return b.record(id, data)


@router.post("/achievements/{id}/unlock")
def unlock(b: Current, id: str, data: s.Unlock) -> s.TrophyView:
    return b.record(id, data)


@router.post("/achievements/{id}/corrections")
def correct(b: Current, id: str, data: s.Correction) -> s.TrophyView:
    return b.record(id, data)


@router.get("/history")
def history(b: Current, filters: Annotated[s.HistoryFilter, Query()]) -> s.Results[s.EventView]:
    return b.history(filters)


@router.get("/stats")
def stats(b: Current) -> s.Stats:
    return b.stats()


@router.get("/export")
def export(b: Web, response: Response) -> Backup:
    """Esportazione privata, include i dati segreti."""
    response.headers["Content-Disposition"] = 'attachment; filename="life-platinum.json"'
    return export_data(b)


@router.post("/import")
def load(b: Web, data: Backup) -> s.Stats:
    return restore(b, data)


@router.get("/export/goals")
def goals(b: Web, response: Response) -> Goals:
    """Collezioni attive e obiettivi, anche segreti, senza dati di avanzamento."""
    response.headers["Content-Disposition"] = 'attachment; filename="life-platinum-goals.json"'
    return export_goals(b)


@router.post("/import/goals", status_code=201)
def add_goals(b: Web, data: Goals) -> s.Stats:
    """Aggiunge nuove collezioni senza modificare quelle esistenti."""
    return import_goals(b, data)
