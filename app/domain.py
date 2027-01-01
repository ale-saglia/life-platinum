from collections import defaultdict
from datetime import date, datetime
from hashlib import sha256
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app import schemas as s
from app.models import Achievement as A
from app.models import Collection as C
from app.models import Event, User, now

DEFAULT_COLLECTION = s.CollectionData(name="Non categorizzati", icon="star")


def require(condition, message="Operazione non valida", code=409):
    if not condition:
        raise HTTPException(code, message)


def fields(obj, schema):
    return {key: getattr(obj, key) for key in schema.model_fields}


def stamp(t):
    return t.isoformat() + "Z" if t else None


def secret(a):
    return a.hidden and not a.unlocked_at


def status(a):
    return "unlocked" if a.unlocked_at else "in_progress" if a.progress else "locked"


def trophy(a, reveal=False):
    data = fields(a, s.Trophy)
    masked = bool(secret(a) and not reveal)
    if masked:
        data.update(
            title="Trofeo segreto", description="", criterion="Contenuto nascosto", icon="moon"
        )
    return dict(
        data,
        id=a.id,
        masked=masked,
        progress=a.progress,
        status=status(a),
        archived_at=stamp(a.archived_at),
        unlocked_at=stamp(a.unlocked_at),
        achieved_on=a.achieved_on,
    )


def paginate(db, stmt, f, serialize):
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    return {
        "total": total,
        "offset": f.offset,
        "limit": f.limit,
        "items": [serialize(x) for x in db.execute(stmt.offset(f.offset).limit(f.limit))],
    }


def summary(items):
    needed = [a for a in items if a.required_for_platinum and a.rarity != "platinum"]
    return {
        "total": len(items),
        "unlocked": sum(bool(a.unlocked_at) for a in items),
        "required": len(needed),
        "completed": sum(bool(a.unlocked_at) for a in needed),
    }


class Board:
    def __init__(self, db: Session, user: User, source: str):
        self.db = db
        self.user = user
        self.source = source
        self.owner = user.id

    def today(self):
        return datetime.now(ZoneInfo(self.user.timezone)).date()

    def profile(self):
        return dict(
            id=self.owner,
            login=self.user.login,
            admin=self.user.admin,
            **fields(self.user, s.Profile),
        )

    def query(self, model):
        return select(model).where(model.owner_id == self.owner)

    def owned(self, model, id):
        obj = self.db.scalar(self.query(model).where(model.id == id))
        require(obj is not None, "Elemento non trovato", 404)
        return obj

    def default_collection(self):
        return self.db.scalars(self.query(C).where(C.is_default)).one()

    def active(self):
        return self.query(A).where(A.archived_at.is_(None))

    def collection(self, c, items=None):
        if items is None:
            items = list(self.db.scalars(self.active().where(A.collection_id == c.id)))
        return dict(
            id=c.id,
            is_default=c.is_default,
            **fields(c, s.CollectionData),
            archived_at=stamp(c.archived_at),
            platinum=next((status(a) for a in items if a.rarity == "platinum"), None),
            **summary(items),
        )

    def collections(self, f: s.CollectionsFilter):
        stmt = self.query(C).where(
            C.archived_at.is_not(None) if f.archived else C.archived_at.is_(None)
        )
        if f.season:
            stmt = stmt.where(C.season == f.season)
        page = paginate(self.db, stmt.order_by(C.created_at.desc(), C.id), f, lambda row: row[0])
        groups = defaultdict(list)
        for a in self.db.scalars(
            self.active().where(A.collection_id.in_([c.id for c in page["items"]]))
        ):
            groups[a.collection_id].append(a)
        page["items"] = [self.collection(c, groups[c.id]) for c in page["items"]]
        return page

    def save_collection(self, data, id=None):
        c = self.owned(C, id) if id else C(owner_id=self.owner)
        if id and c.is_default:
            require(not data.archived, "La collezione predefinita deve restare attiva")
        self.apply(c, s.CollectionData, data, id)
        c.season = c.season or None
        self.platinum(c)
        return self.collection(c)

    def apply(self, obj, schema, data, id):
        changes = data.model_dump(exclude_unset=True)
        archived = changes.pop("archived", None)
        values = schema.model_validate((fields(obj, schema) if id else {}) | changes)
        for k, v in values.model_dump().items():
            setattr(obj, k, v)
        if archived is not None:
            obj.archived_at = now() if archived else None
        self.db.add(obj)
        self.db.flush()

    def achievements(self, f: s.Filters):
        archived = or_(A.archived_at.is_not(None), C.archived_at.is_not(None))
        stmt = (
            self.query(A)
            .join(C, A.collection_id == C.id)
            .where(C.owner_id == self.owner, archived if f.archived else ~archived)
        )
        if f.season:
            stmt = stmt.where(C.season == f.season)
        if f.collection_id:
            stmt = stmt.where(A.collection_id == f.collection_id)
        if f.rarity:
            stmt = stmt.where(A.rarity == f.rarity)
        if f.status:
            stmt = stmt.where(
                A.unlocked_at.is_not(None)
                if f.status == "unlocked"
                else and_(
                    A.unlocked_at.is_(None),
                    A.progress > 0 if f.status == "in_progress" else A.progress == 0,
                )
            )
        if f.year:
            stmt = stmt.where(A.achieved_on.between(date(f.year, 1, 1), date(f.year, 12, 31)))
        if f.q:
            stmt = stmt.where(
                or_(A.hidden.is_(False), A.unlocked_at.is_not(None)),
                or_(
                    *(
                        col.icontains(f.q, autoescape=True)
                        for col in (A.title, A.description, A.criterion)
                    )
                ),
            )
        return paginate(
            self.db, stmt.order_by(A.created_at.desc(), A.id), f, lambda row: trophy(row[0])
        )

    def save_achievement(self, data, id=None):
        a = self.owned(A, id) if id else A(owner_id=self.owner)
        if not id and data.collection_id is None:
            data = data.model_copy(update={"collection_id": self.default_collection().id})
        c = self.owned(C, a.collection_id if id else data.collection_id)
        require(not c.archived_at, "Ripristina prima la collezione")
        if id:
            require(
                not (secret(a) and data.hidden is False),
                "Il segreto resta nascosto fino allo sblocco",
            )
            if data.rarity:
                require(
                    (a.rarity == "platinum") == (data.rarity == "platinum"),
                    "Il ruolo del platino è fisso",
                )
        self.apply(a, s.Trophy, data, id)
        if not a.archived_at and a.rarity == "platinum":
            require(
                not self.db.scalar(
                    self.active().where(
                        A.collection_id == c.id, A.id != a.id, A.rarity == "platinum"
                    )
                ),
                "Esiste già un platino attivo",
            )
        if a.target and not a.unlocked_at and a.progress >= a.target:
            self.unlock(a, self.today())
            self.event(a, "unlock", a.achieved_on)
        self.platinum(c)
        return trophy(a)

    def unlock(self, a, day):
        a.unlocked_at = now()
        a.achieved_on = day

    def platinum(self, c):
        if c.archived_at:
            return
        items = list(self.db.scalars(self.active().where(A.collection_id == c.id)))
        platinum = next((a for a in items if a.rarity == "platinum"), None)
        required = [a for a in items if a.required_for_platinum and a.rarity != "platinum"]
        if (
            platinum
            and not platinum.unlocked_at
            and required
            and all(a.unlocked_at for a in required)
        ):
            self.unlock(platinum, max(a.achieved_on for a in required))
            self.event(platinum, "platinum", platinum.achieved_on)

    def event(self, a, kind, day, data=None, fingerprint=None):
        self.db.add(
            Event(
                owner_id=self.owner,
                achievement_id=a.id,
                event_type=kind,
                value=a.progress if a.target else int(bool(a.unlocked_at)),
                source=self.source,
                occurred_on=day,
                note=data.note if data else "",
                evidence_url=str(data.evidence_url) if data and data.evidence_url else None,
                idempotency_key=data.idempotency_key if data else None,
                fingerprint=fingerprint,
            )
        )
        self.db.flush()

    def record(self, id, data: s.Progress | s.Unlock | s.Correction):
        a = self.owned(A, id)
        fingerprint = sha256(
            (id + type(data).__name__ + data.model_dump_json()).encode()
        ).hexdigest()
        previous = self.db.scalar(
            self.query(Event).where(Event.idempotency_key == data.idempotency_key)
        )
        if previous:
            require(previous.fingerprint == fingerprint, "Chiave già usata per un'altra operazione")
            return trophy(a)
        c = self.owned(C, a.collection_id)
        require(not (c.archived_at or a.archived_at), "Elemento archiviato")
        day = data.occurred_on or self.today()
        require(day <= self.today(), "La data non può essere futura", 422)
        if isinstance(data, s.Correction):
            require(a.target or data.value <= 1, "Usa 0 o 1 per un trofeo manuale", 422)
            require(
                a.rarity != "platinum" or data.value == 0, "Il platino si sblocca automaticamente"
            )
            if a.target:
                a.progress = data.value
            if data.value >= (a.target or 1):
                self.unlock(a, day)
            else:
                a.unlocked_at = a.achieved_on = None
            kind = "correction"
        else:
            require(not a.unlocked_at, "Trofeo già sbloccato")
            require(a.rarity != "platinum", "Il platino si sblocca automaticamente")
            if isinstance(data, s.Progress):
                require(a.target, "Questo trofeo è manuale")
                value = data.value if data.value is not None else a.progress + data.delta
                require(
                    a.progress < value <= 1_000_000_000, "Aumenta il valore o usa una correzione"
                )
                a.progress = value
                if value >= a.target:
                    self.unlock(a, day)
            else:
                require(not a.target, "Registra un avanzamento per questo trofeo")
                self.unlock(a, day)
            kind = "unlock" if a.unlocked_at else "progress"
        self.event(a, kind, day, data, fingerprint)
        self.platinum(c)
        require(
            a.rarity != "platinum" or not a.unlocked_at, "Correggi prima i requisiti del platino"
        )
        return trophy(a)

    def history(self, f: s.HistoryFilter):
        stmt = (
            select(Event, A)
            .join(A, Event.achievement_id == A.id)
            .where(Event.owner_id == self.owner, A.owner_id == self.owner)
        )
        if f.achievement_id:
            stmt = stmt.where(A.id == f.achievement_id)
        if f.unlocks_only:
            stmt = stmt.where(
                Event.event_type.in_(["unlock", "platinum"]), A.unlocked_at.is_not(None)
            )

        def serialize(row):
            e, a = row
            return {
                "id": e.id,
                "achievement_id": a.id,
                "title": trophy(a)["title"],
                "rarity": a.rarity,
                "icon": trophy(a)["icon"],
                "event_type": e.event_type,
                "value": e.value,
                "created_at": stamp(e.created_at),
                "occurred_on": e.occurred_on,
                "source": e.source,
                "note": "" if secret(a) else e.note,
                "evidence_url": None if secret(a) else e.evidence_url,
            }

        return paginate(self.db, stmt.order_by(Event.created_at.desc(), Event.id), f, serialize)

    def stats(self):
        items = list(
            self.db.scalars(
                self.active()
                .join(C, A.collection_id == C.id)
                .where(C.archived_at.is_(None), C.owner_id == self.owner)
            )
        )
        seasons = {
            season: []
            for season in self.db.scalars(
                select(C.season)
                .where(C.owner_id == self.owner, C.archived_at.is_(None), C.season.is_not(None))
                .distinct()
                .order_by(C.season.desc())
            )
        }
        mapping = dict(
            self.db.execute(select(C.id, C.season).where(C.owner_id == self.owner)).all()
        )
        counts = {"bronze": 0, "silver": 0, "gold": 0, "platinum": 0}
        for a in items:
            if a.unlocked_at:
                counts[a.rarity] += 1
            if season := mapping[a.collection_id]:
                seasons[season].append(a)
        return dict(
            **summary(items), rarities=counts, seasons={k: summary(v) for k, v in seasons.items()}
        )
