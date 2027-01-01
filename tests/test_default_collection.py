from alembic.config import Config
from conftest import add, group, second, token
from sqlalchemy import text
from test_mcp import rpc

from alembic import command
from app.db import engine

api_root = "/api/v1/"
groups = api_root + "collections"
trophies = api_root + "achievements"
goal = {"title": "Nuovo progetto", "criterion": "Completa la prima versione", "rarity": "bronze"}


def default_group(api):
    values = [g for g in api.get(groups).json()["items"] if g["is_default"]]
    assert len(values) == 1
    return values[0]


def test_default_owner_and_selection(api):
    first = default_group(api)
    assert first["name"] == "Non categorizzati" and first["total"] == 0
    assert "Nuovo trofeo" in api.get("/").text
    other = api.post(groups, json={"name": "Alfabeto"}).json()["id"]
    assert f'value="{first["id"]}" selected' in api.get("/achievements/new").text
    assert f'value="{other}" selected' in api.get("/achievements/new?collection_id=" + other).text
    assert api.post(trophies, json=goal).json()["collection_id"] == first["id"]
    assert api.post(trophies, json=goal | {"collection_id": other}).json()["collection_id"] == other
    assert api.patch(groups + "/" + first["id"], json={"archived": True}).status_code == 409
    assert api.patch(groups + "/" + first["id"], json={"name": "Liberi"}).status_code == 200
    assert api.post(trophies, json=goal).json()["collection_id"] == first["id"]
    second(api)
    current = default_group(api)
    assert current["id"] != first["id"] and current["total"] == 0
    assert api.post(trophies, json=goal | {"collection_id": first["id"]}).status_code == 404
    result = rpc(
        api, token(api), "tools/call", {"name": "create_achievement", "arguments": {"data": goal}}
    )
    assert result["structuredContent"]["collection_id"] == current["id"]


def test_default_backup(api):
    api.post(trophies, json=goal)
    data = api.get(api_root + "export").json()
    assert api.post(api_root + "import", json=data).status_code == 409
    second(api)
    assert api.post(api_root + "import", json=data).status_code == 200
    assert default_group(api)["total"] == 1
    assert api.get(groups).json()["total"] == 1


def test_default_goals(api):
    api.post(trophies, json=goal)
    data = api.get(api_root + "export/goals").json()
    second(api)
    assert api.post(api_root + "import/goals", json=data).status_code == 201
    assert default_group(api)["total"] == 1
    assert api.get(groups).json()["total"] == 1


def test_upgrade_existing_accounts(api):
    # Recreate two pre-upgrade accounts, one of which already has the desired collection.
    first = default_group(api)
    add(api, first["id"])
    second(api)
    other = default_group(api)
    existing = group(api)
    add(api, existing)
    config = Config("alembic.ini")
    command.downgrade(config, "ed7a4c6f4a56")
    try:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM collections WHERE id=:id"), {"id": other["id"]})
    finally:
        command.upgrade(config, "head")
    assert default_group(api)["name"] == "Non categorizzati"
    assert api.get(groups).json()["total"] == 2
    assert api.get(groups + "/" + existing).json()["total"] == 1
    with engine.connect() as conn:
        assert conn.scalar(text("SELECT count(*) FROM collections WHERE is_default")) == 2
        assert conn.scalar(
            text("SELECT is_default FROM collections WHERE id=:id"), {"id": first["id"]}
        )
        assert conn.scalar(text("SELECT count(*) FROM achievements")) == 2
