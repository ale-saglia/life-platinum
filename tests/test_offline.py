from concurrent.futures import ThreadPoolExecutor

from conftest import add, group, second, token
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app import config, main

endpoint = "/api/v1/offline"


def test_public_shell_and_private_snapshot(api):
    id = add(api, group(api), "Riservato", hidden=True, type="count", target=4)
    api.post(
        f"/api/v1/achievements/{id}/progress",
        json={"idempotency_key": "secret-activity", "delta": 1, "note": "Riservato"},
    )
    shell = api.get("/offline")
    assert shell.status_code == 200
    board = api.get(endpoint)
    assert board.status_code == 200
    assert board.headers["Cache-Control"] == "no-store"
    assert "Riservato" not in board.text
    data = board.json()
    assert data["account"] not in shell.text and "Riservato" not in shell.text
    assert data["achievements"][0]["masked"]
    assert data["history"][0]["note"] == ""
    assert api.get(endpoint, headers=token(api)).status_code == 403
    assert TestClient(main.app, base_url=config.ORIGIN).get(endpoint).status_code == 401
    second(api)
    assert id not in api.get(endpoint).text
    assert api.get(endpoint, headers={"X-Life-Account": data["account"]}).status_code == 403


def test_replay_deduplication_and_identity(api):
    owner = api.get(endpoint).json()["account"]
    cmd = {
        "account": owner,
        "key": "create-123",
        "kind": "newCollection",
        "data": {"name": "Offline"},
    }
    assert api.post(endpoint, json=cmd, headers={"X-Life-CSRF": ""}).status_code == 403
    with ThreadPoolExecutor(2) as pool:
        copies = list(pool.map(lambda _: api.post(endpoint, json=cmd).json(), range(2)))
    assert copies[0]["id"] == copies[1]["id"]
    assert api.post(endpoint, json=cmd | {"data": {"name": "Other"}}).status_code == 409
    id = copies[0]["id"]
    new = cmd | {
        "key": "create-124",
        "kind": "newTrophy",
        "data": {"collection_id": id, "title": "Test", "criterion": "Fatto", "rarity": "bronze"},
    }
    first = api.post(endpoint, json=new).json()
    assert api.post(endpoint, json=new).json()["id"] == first["id"]
    assert api.get(endpoint).json()["stats"]["total"] == 1
    second(api)
    assert api.post(endpoint, json=cmd).status_code == 403
    assert (
        api.post(endpoint, json=new | {"account": api.get(endpoint).json()["account"]}).status_code
        == 404
    )
    assert api.get(endpoint).json()["stats"]["total"] == 0


def test_replay_progress_conflict_and_recovery(api):
    id = add(api, group(api), type="count", target=4)
    board = api.get(endpoint).json()
    cmd = {
        "account": board["account"],
        "kind": "progress",
        "key": "progress-1",
        "id": id,
        "base": board["achievements"][0]["revision"],
        "data": {"idempotency_key": "progress-1", "delta": 2},
    }
    result = api.post(endpoint, json=cmd)
    assert result.status_code == 200, result.text
    assert api.post(endpoint, json=cmd).json()["replayed"]
    assert api.get(endpoint).json()["achievements"][0]["progress"] == 2
    new = cmd | {"key": "progress-2", "data": {"idempotency_key": "progress-2", "delta": 2}}
    assert api.post(endpoint, json=new).status_code == 412
    assert api.post(endpoint, json=new | {"base": result.json()["revision"]}).json()["unlocked"]
    assert len(api.get(endpoint).json()["history"]) == 2
    assert api.post(endpoint, json=cmd).status_code == 200
    assert len(api.get(endpoint).json()["history"]) == 2


def test_replay_edit_from_html_and_conflicting_updates(api):
    id = add(api, group(api))
    data = api.get(endpoint).json()
    rev = data["achievements"][0]["revision"]
    assert rev in api.get("/achievements/" + id + "/edit").text
    change = {
        "account": data["account"],
        "kind": "editTrophy",
        "key": "offline-rename",
        "id": id,
        "base": rev,
        "data": {"title": "Offline"},
    }
    api.patch("/api/v1/achievements/" + id, json={"title": "Online"})
    assert api.post(endpoint, json=change).status_code == 412
    assert api.get(endpoint).json()["achievements"][0]["title"] == "Online"


def test_queue_saved_by_an_earlier_version(api):
    """This version still accepts creations, edits and corrections queued by 0.2.0."""
    id = add(api, group(api), "Before", type="count", target=9)
    board = api.get(endpoint).json()

    def send(kind, key, data, **existing):
        command = {"account": board["account"], "kind": kind, "key": key, "data": data} | existing
        result = api.post(endpoint, json=command)
        assert result.status_code == 200, result.text
        again = api.post(endpoint, json=command).json()
        assert again["replayed"] and again["revision"] == result.json()["revision"]
        return {"id": result.json()["id"], "base": result.json()["revision"]}

    collection = send("newCollection", "old-group", {"name": "Offline", "season": ""})
    data = {"title": "Private", "criterion": "Done", "rarity": "bronze", "hidden": True}
    made = send(
        "newTrophy",
        "old-trophy",
        data | {"collection_id": collection["id"], "type": "count", "target": 3},
    )
    send("progress", "old-progress", {"delta": 2, "idempotency_key": "old-progress"}, **made)
    send("editCollection", "old-rename", {"name": "Renamed"}, **collection)
    item = {"id": id, "base": board["achievements"][0]["revision"]}
    item = send("editTrophy", "old-edit", {"title": "After"}, **item)
    correction = {"value": 4, "note": "Why", "confirmed": True, "idempotency_key": "old-correct"}
    item = send("corrections", "old-correct", correction, **item)
    item = send("progress", "new-progress", {"delta": 1, "idempotency_key": "new-progress"}, **item)
    send("editTrophy", "old-archive", {"archived": True}, **item)

    response = api.get(endpoint)
    assert "Private" not in response.text
    board = response.json()
    trophies = {a["id"]: a for a in board["achievements"]}
    assert trophies[made["id"]]["masked"] and trophies[made["id"]]["progress"] == 2
    assert trophies[id]["title"] == "After" and trophies[id]["progress"] == 5
    assert trophies[id]["archived_at"] and len(board["history"]) == 3
    assert any(c["name"] == "Renamed" for c in board["collections"])


def test_liveness_never_uses_database(client, monkeypatch):
    def offline():
        raise OperationalError("private", {}, RuntimeError("unavailable"))

    assert client.get("/ready").status_code == 200
    monkeypatch.setattr(main, "transaction", offline)
    assert client.get("/health").json() == {"ok": True}
    response = client.get("/ready")
    assert response.status_code == 503 and response.json() == {"ok": False}
