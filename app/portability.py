from datetime import UTC, date, datetime
from typing import Literal

from pydantic import AwareDatetime, Field, HttpUrl, model_validator

from app import schemas as s
from app.domain import DEFAULT_COLLECTION, Board, fields, require, stamp
from app.models import Achievement, Collection, Event, uid


class Row(s.Input):
    id: s.Name
    created_at: AwareDatetime


class Group(Row, s.CollectionData):
    is_default: bool = False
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


def untouched_default(group):
    return group.is_default and fields(group, s.CollectionData) == DEFAULT_COLLECTION.model_dump()


def export_data(board: Board):
    def rows(model, schema):
        return [
            {k: stamp(v) if isinstance(v, datetime) else v for k, v in fields(obj, schema).items()}
            for obj in board.db.scalars(board.query(model).order_by(model.created_at))
        ]

    groups = rows(Collection, Group)
    achievements = rows(Achievement, Item)
    used = {item["collection_id"] for item in achievements}
    return Backup(
        version=1,
        profile=fields(board.user, s.Profile),
        collections=[g for g in groups if g["id"] in used or not untouched_default(Group(**g))],
        achievements=achievements,
        history=rows(Event, Entry),
    )


def restore(b: Board, data: Backup):
    default = b.default_collection()
    require(
        untouched_default(default)
        and not b.db.scalar(b.query(Collection).where(~Collection.is_default).limit(1))
        and not b.db.scalar(b.query(Achievement).limit(1)),
        "Importazione consentita solo con una bacheca vuota",
    )
    defaults = [g for g in data.collections if g.is_default]
    if not defaults:
        # Older v1 backups had no marker. Follow the same rule as the upgrade.
        defaults = [
            g
            for g in data.collections
            if "is_default" not in g.model_fields_set
            and g.name == DEFAULT_COLLECTION.name
            and not g.season
            and not g.archived_at
        ][:1]
    require(
        len(defaults) <= 1 and not any(g.archived_at for g in defaults),
        "Collezione predefinita non valida",
        422,
    )
    if defaults:
        b.db.delete(default)
        b.db.flush()
    for key, value in data.profile.model_dump().items():
        setattr(b.user, key, value)

    def insert(model, rows, foreign=None, parents=None):
        ids = {}
        for row in rows:
            require(row.id not in ids, "Identificativo duplicato", 422)
            values = row.model_dump()
            if model is Collection:
                values["is_default"] = row in defaults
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


class GoalCollection(s.CollectionData):
    achievements: list[s.Goal]

    @model_validator(mode="after")
    def unique_platinum(self):
        if sum(item.rarity == "platinum" for item in self.achievements) > 1:
            raise ValueError("È ammesso un solo platino per collezione")
        return self


class Goals(s.Input):
    version: Literal[1]
    kind: Literal["goals"]
    collections: list[GoalCollection]


def export_goals(board: Board) -> Goals:
    active = board.query(Collection).where(Collection.archived_at.is_(None))
    groups = {
        group.id: GoalCollection(**fields(group, s.CollectionData), achievements=[])
        for group in board.db.scalars(active.order_by(Collection.created_at, Collection.id))
    }
    for item in board.db.scalars(board.active().order_by(Achievement.created_at, Achievement.id)):
        if item.collection_id in groups:
            groups[item.collection_id].achievements.append(s.Goal(**fields(item, s.Goal)))
    default_id = board.default_collection().id
    if not groups[default_id].achievements:
        del groups[default_id]
    return Goals(version=1, kind="goals", collections=list(groups.values()))


def import_goals(board: Board, data: Goals):
    default = board.default_collection()
    can_reuse = untouched_default(default) and not board.db.scalar(
        board.query(Achievement).where(Achievement.collection_id == default.id).limit(1)
    )
    for group in data.collections:
        attributes = fields(group, s.CollectionData)
        if can_reuse and attributes == DEFAULT_COLLECTION.model_dump():
            group_id = default.id
            can_reuse = False
        else:
            group_id = uid()
            board.db.add(Collection(id=group_id, owner_id=board.owner, **attributes))
            board.db.flush()
        board.db.add_all(
            Achievement(owner_id=board.owner, collection_id=group_id, **goal.model_dump())
            for goal in group.achievements
        )
    board.db.flush()
    return board.stats()
