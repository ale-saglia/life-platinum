import ast
import re
from pathlib import Path
from typing import get_args

import pytest
from conftest import account, add, group, password

from app import schemas as s
from app.i18n import CATALOGS, ROOT, preferred


def test_catalogs_cover_ui_and_errors():
    en = CATALOGS["en"]
    assert {path.stem for path in ROOT.glob("*.json")} == CATALOGS.keys()
    for lang, catalog in CATALOGS.items():
        assert catalog.keys() == en.keys(), lang
        assert all(isinstance(value, str) and value.strip() for value in catalog.values())

    keys = set()
    for pattern in ("templates/*.html", "static/*.js", "*.py"):
        for path in Path("app").glob(pattern):
            source = path.read_text()
            if path.suffix != ".py":
                keys.update(re.findall(r"\bt\.(\w+)", source))
            keys.update(re.findall(r'\bt\["(\w+)"\]', source))
            if path.suffix != ".py":
                continue
            for call in ast.walk(ast.parse(source)):
                if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Name):
                    continue
                pos = {"require": 1, "HTTPException": 1, "problem": 1, "ValueError": 0}.get(
                    call.func.id
                )
                if pos is None or len(call.args) <= pos:
                    continue
                arg = call.args[pos]
                if isinstance(arg, ast.Constant) and path.stem not in ("config", "backup"):
                    keys.add(arg.value)
    for enum in (s.Icon, s.Status, s.Rarity):
        keys.update(get_args(enum))
    assert not keys.difference(en)


@pytest.mark.parametrize(
    "header,expected",
    [
        ("", "en"),
        ("de-DE, fr", "en"),
        ("it-CH,en;q=0.9", "it"),
        ("IT;q=0.2, en-US;q=0.8", "en"),
        ("it;q=0", "en"),
        ("en;q=bad,it;q=0.7", "it"),
    ],
)
def test_language_negotiation(header, expected):
    assert preferred(header) == expected


def test_account_language_survives_login_and_partial_updates(api):
    assert "Welcome back" in api.get("/login").text
    assert "Bentornato" in api.get("/login", headers={"Accept-Language": "it-IT"}).text
    assert "Bacheca" in api.get("/", headers={"Accept-Language": "en"}).text
    user = account("other") | {"language": "en"}
    assert api.post("/api/v1/users", json=user).status_code == 200
    api.post("/api/v1/login", json={"login": "other", "password": password})
    assert "Dashboard" in api.get("/", headers={"Accept-Language": "it"}).text
    assert api.get("/api/v1/offline").json()["language"] == "en"
    assert api.patch("/api/v1/me", json={"display_name": "A"}).json()["language"] == "en"
    assert api.patch("/api/v1/me", json={"display_name": "A", "language": "fr"}).status_code == 422
    assert api.get("/api/v1/me").json()["language"] == "en"
    assert "Uncategorized" in api.get("/achievements/new").text
    bad_zone = api.patch("/api/v1/me", json={"display_name": "A", "timezone": "Moon"})
    assert "Invalid time zone" in bad_zone.json()["detail"]
    assert api.get("/api/v1/achievements/missing").json()["detail"] == "Item not found"
    api.post("/api/v1/login", json={"login": "primo", "password": password})
    assert "Bacheca" in api.get("/").text


def test_language_change_preserves_content_and_revisions(api):
    c = group(api)
    a = add(api, c, "Bacheca [[board]]", type="count", target=2500)
    secret = add(api, c, "Do not reveal", hidden=True)
    path = "/achievements/" + a
    api.post(
        "/api/v1" + path + "/progress",
        json={"idempotency_key": "event-001", "delta": 1100, "occurred_on": "2024-12-17"},
    )
    before = api.get("/api/v1/offline").json()
    assert "1.100 / 2.500" in api.get(path).text
    assert "17/12/2024" in api.get("/history").text
    assert "Trofeo segreto" in api.get("/achievements").text
    api.patch("/api/v1/me", json={"display_name": "A", "language": "en"})
    after = api.get("/api/v1/offline").json()
    assert [a["revision"] for a in before["achievements"]] == [
        a["revision"] for a in after["achievements"]
    ]
    assert after["history"] == before["history"]
    assert "12/17/2024" in api.get("/history").text
    assert "1,100 / 2,500" in api.get(path).text
    assert "Bacheca [[board]]" in api.get(path).text
    for url in ("/achievements", "/achievements/" + secret, "/api/v1/offline"):
        response = api.get(url)
        assert "Secret trophy" in response.text
        assert "Do not reveal" not in response.text
    assert api.get("/api/v1/export").json()["profile"]["language"] == "en"
