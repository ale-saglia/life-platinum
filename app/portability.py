from datetime import UTC, date, datetime
from typing import Literal

from pydantic import AwareDatetime, Field, HttpUrl

from app import schemas as s
from app.domain import Board, fields, require, stamp
from app.models import Achievement, Collection, Event, uid


class Row(s.Input):
    id: s.Name
    created_at: AwareDatetime


class Group(Row, s.CollectionData):
    archived_at: AwareDatetime | None


class Item(Row, s.Trophy):
    archived_at: AwareDatetime | None
    progress: s.Number
    unlocked_at: AwareDatetime | None
    achieved_on: date | None


class Entry(Row):
    achievement_id: s.Name
    event_type: Literal["unlock", "progress", "correction", "platinum"]
    value: s.Number
    note: s.Text
    evidence_url: HttpUrl | None
    occurred_on: date
    source: Literal["web", "api", "mcp"]
    idempotency_key: s.Key | None
    fingerprint: str | None = Field(pattern="^[0-9a-f]{64}$")


class Backup(s.Input):
    version: Literal[1]
    profile: s.Profile
    collections: list[Group]
    achievements: list[Item]
    history: list[Entry]


def export_data(board: Board):
    def rows(model, schema):
        return [
            {k: stamp(v) if isinstance(v, datetime) else v for k, v in fields(obj, schema).items()}
            for obj in board.db.scalars(board.query(model).order_by(model.created_at))
        ]

    return Backup(
        version=1,
        profile=fields(board.user, s.Profile),
        collections=rows(Collection, Group),
        achievements=rows(Achievement, Item),
        history=rows(Event, Entry),
    )


def restore(b: Board, data: Backup):
    require(
        not b.db.scalar(b.query(Collection).limit(1)),
        "Importazione consentita solo con una bacheca vuota",
    )
    for key, value in data.profile.model_dump().items():
        setattr(b.user, key, value)

    def insert(model, rows, foreign=None, parents=None):
        ids = {}
        for row in rows:
            require(row.id not in ids, "Identificativo duplicato", 422)
            values = row.model_dump()
            ids[row.id] = values["id"] = uid()
            if foreign:
                require(values[foreign] in parents, "Riferimento non valido", 422)
                values[foreign] = parents[values[foreign]]
            for key, v in values.items():
                if isinstance(v, datetime):
                    values[key] = v.astimezone(UTC).replace(tzinfo=None)
                if isinstance(v, HttpUrl):
                    values[key] = str(v)
            b.db.add(model(**values, owner_id=b.owner))
        b.db.flush()
        return ids

    groups = insert(Collection, data.collections)
    platinum = set()
    for a in data.achievements:
        require(
            bool(a.unlocked_at) == bool(a.achieved_on)
            and (a.progress == 0 if not a.target else a.progress < a.target or a.unlocked_at),
            "Stato del trofeo incoerente",
            422,
        )
        if a.rarity == "platinum" and not a.archived_at:
            require(a.collection_id not in platinum, "Platino duplicato", 422)
            platinum.add(a.collection_id)
    trophies = insert(Achievement, data.achievements, "collection_id", groups)
    insert(Event, data.history, "achievement_id", trophies)
    return b.stats()
