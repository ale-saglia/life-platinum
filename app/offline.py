"""Private device snapshots and idempotent replay of board operations."""

from collections import defaultdict
from hashlib import sha256
from typing import Annotated, Literal

from fastapi import APIRouter, Request
from pydantic import Field

from app import auth
from app import schemas as s
from app.auth import Web
from app.domain import require, stamp
from app.models import Achievement, Collection, Credential, SyncReceipt

router = APIRouter(prefix="/api/v1/offline", tags=["Offline"])


def revision(obj):
    # Include the private definition for conflict detection, never in the response.
    state = {col.name: getattr(obj, col.name) for col in obj.__table__.columns}
    return sha256(repr(sorted(state.items())).encode()).hexdigest()


@router.get("")
def snapshot(b: Web, request: Request):
    """Snapshot for a trusted browser. Use ordinary masked views, never the private backup."""
    session = b.db.scalar(
        b.query(Credential).where(Credential.digest == auth.digest(request.cookies[auth.cookie]))
    )
    groups = defaultdict(list)
    items = []
    for a in b.db.scalars(
        b.query(Achievement).order_by(Achievement.created_at.desc(), Achievement.id)
    ):
        if not a.archived_at:
            groups[a.collection_id].append(a)
        items.append(b.trophy(a) | {"revision": revision(a)})
    collections = [
        b.collection(c, groups[c.id]) | {"revision": revision(c)}
        for c in b.db.scalars(
            b.query(Collection).order_by(Collection.created_at.desc(), Collection.id)
        )
    ]
    return {
        "account": b.owner,
        "expires": stamp(session.expires_at),
        "timezone": b.user.timezone,
        "language": b.user.language,
        "collections": collections,
        "achievements": items,
        "stats": b.stats(),
        "history": b.history(s.HistoryFilter(limit=100))["items"],
    }


class Command(s.Input):
    account: s.Name
    key: s.Key


# The web app now queues only progress and unlocks. Devices can still hold creations,
# edits and corrections saved by an earlier version, so this version accepts them.
class CreateCollection(Command):
    kind: Literal["newCollection"]
    data: s.CollectionData


class CreateTrophy(Command):
    kind: Literal["newTrophy"]
    data: s.NewTrophy


class Existing(Command):
    id: s.Name
    base: s.Name


class EditCollection(Existing):
    kind: Literal["editCollection"]
    data: s.CollectionPatch


class EditTrophy(Existing):
    kind: Literal["editTrophy"]
    data: s.TrophyPatch


class Progress(Existing):
    kind: Literal["progress"]
    data: s.Progress


class Unlock(Existing):
    kind: Literal["unlock"]
    data: s.Unlock


class Correction(Existing):
    kind: Literal["corrections"]
    data: s.Correction


Change = Annotated[
    CreateCollection | CreateTrophy | EditCollection | EditTrophy | Progress | Unlock | Correction,
    Field(discriminator="kind"),
]


@router.post("")
def replay(b: Web, command: Change):
    """Apply one command under the authenticated account's write lock."""
    require(command.account == b.owner, "originalAccount", 403)
    fingerprint = sha256(command.model_dump_json(exclude_unset=True).encode()).hexdigest()
    prior = b.db.scalar(b.query(SyncReceipt).where(SyncReceipt.command_id == command.key))
    if prior:
        require(prior.fingerprint == fingerprint, "changeKey")
        return {"id": prior.resource_id, "revision": prior.revision, "replayed": True}

    model = Collection if isinstance(command, (CreateCollection, EditCollection)) else Achievement
    target = None
    if isinstance(command, Existing):
        target = command.id
        require(
            command.base == revision(b.owned(model, target)),
            "conflict",
            412,
        )

    if model is Collection:
        result = b.save_collection(command.data, target)
    elif isinstance(command, (CreateTrophy, EditTrophy)):
        result = b.save_achievement(command.data, target)
    else:
        require(command.key == command.data.idempotency_key, "eventKey", 422)
        result = b.record(target, command.data)
    version = revision(b.owned(model, result["id"]))
    b.db.add(
        SyncReceipt(
            owner_id=b.owner,
            command_id=command.key,
            fingerprint=fingerprint,
            resource_id=result["id"],
            revision=version,
        )
    )
    return {"id": result["id"], "revision": version, "unlocked": bool(result.get("unlocked_at"))}
