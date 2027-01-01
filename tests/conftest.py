import os
import secrets
import tempfile

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient

from alembic import command

tmp = tempfile.TemporaryDirectory()
os.environ.update(
    DATABASE_URL=os.getenv("TEST_DATABASE_URL", f"sqlite:///{tmp.name}/test.db"),
    PUBLIC_URL="http://localhost:8000",
    SETUP_KEY=secrets.token_urlsafe(),
    MCP_ENABLED="true",
    OAUTH_ISSUER="",
    OAUTH_SUBJECTS="{}",
)

from sqlalchemy import inspect

from app import auth, config
from app.db import engine
from app.main import app
from app.models import Base


@pytest.fixture(scope="session")
def client():
    if inspect(engine).get_table_names():
        pytest.fail("TEST_DATABASE_URL deve indicare un database vuoto e dedicato")
    command.upgrade(Config("alembic.ini"), "head")
    with TestClient(app, base_url=config.ORIGIN, headers={"X-Life-CSRF": "1"}) as c:
        yield c
    engine.dispose()


password = secrets.token_urlsafe()


def account(login):
    return {"login": login, "display_name": login, "password": password}


@pytest.fixture
def api(client):
    with engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            conn.execute(table.delete())
    auth.attempts.clear()
    client.cookies.clear()
    r = client.post(
        "/api/v1/setup", json=account("primo") | {"setup_key": config.SETUP_KEY, "language": "it"}
    )
    assert r.status_code == 200, r.text
    return client


def second(api):
    assert api.post("/api/v1/users", json=account("secondo")).status_code == 200
    assert (
        api.post("/api/v1/login", json={"login": "secondo", "password": password}).status_code
        == 200
    )


def token(api, scope="write"):
    return {
        "Authorization": "Bearer "
        + api.post("/api/v1/tokens", json={"name": "test", "scope": scope}).json()["token"]
    }


def group(api):
    return api.post("/api/v1/collections", json={"name": "Orizzonti", "season": "2027"}).json()[
        "id"
    ]


def add(api, c, title="Traguardo", **attrs):
    result = api.post(
        "/api/v1/achievements",
        json={"collection_id": c, "title": title, "criterion": "Conferma", "rarity": "bronze"}
        | attrs,
    )
    assert result.status_code == 201, result.text
    return result.json()["id"]
