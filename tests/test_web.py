import os
import re
import shutil
import tomllib
from html import unescape
from pathlib import Path

import pytest
from conftest import add, group


def test_openapi_matches_project_version(client):
    project = tomllib.loads(Path("pyproject.toml").read_text())["project"]
    assert client.get("/openapi.json").json()["info"]["version"] == project["version"]


def test_pages(api):
    c = group(api)
    a = add(api, c, "Riservato", hidden=True)
    for path in [
        "/",
        "/collections",
        "/collections/new",
        f"/collections/{c}/edit",
        "/achievements",
        "/achievements/new",
        f"/achievements/{a}",
        "/history",
        "/settings",
        "/login",
        "/openapi.json",
        "/sw.js",
        "/static/manifest.webmanifest",
    ]:
        r = api.get(path)
        assert r.status_code == 200, path
        assert "Riservato" not in r.text
        assert r.headers["cache-control"] == "no-store"
    assert "Riservato" in api.get(f"/achievements/{a}/edit").text


def test_worker_version_follows_public_content(api, monkeypatch, tmp_path):
    shutil.copytree("app/static", tmp_path / "app/static")
    shutil.copytree("app/templates", tmp_path / "app/templates")

    def version():
        worker = api.get("/sw.js").text
        found = re.search(r"const publicVersion = '([0-9a-f]{16})';", worker)[1]
        for path in ("/offline", "/login", "/"):
            page = api.get(path).text
            assert f'data-version="{found}"' in page
            assert set(re.findall(r"\?v=([^\"]*)", page)) == {found}
        return found

    original = version()
    monkeypatch.chdir(tmp_path)
    # Timestamps and paths outside the app must not matter, only the content.
    for path in Path("app/static").iterdir():
        os.utime(path, (1, 1))
    assert version() == original
    seen = {original}
    for name in (
        "static/app.css",
        "static/local-view.js",
        "static/locales/it.json",
        "static/mark.svg",
        "static/sw.js",
        "templates/offline.html",
        "templates/_activity.html",
    ):
        path = Path("app") / name
        before = path.read_bytes()
        # Insert inside the last block or macro, since text after it is not rendered.
        end = before.rfind(b"{% end") if path.suffix == ".html" else len(before)
        end = len(before) if end < 0 else end
        path.write_bytes(before[:end] + b"\n<!-- changed -->" + before[end:])
        assert version() not in seen, name
        seen.add(version())
        path.write_bytes(before)
        assert version() == original, name
    # Pages outside the shell are never cached, so they do not invalidate it.
    path = Path("app/templates/history.html")
    path.write_text(path.read_text() + "<!-- changed -->")
    assert version() == original


def link(page, label):
    found = re.search(rf'<a href="([^"]*)">{label}</a>', page.text)
    return unescape(found[1]) if found else None


@pytest.mark.parametrize(
    "path, params, pattern",
    [
        ("/history", {"unlocks_only": "true"}, r"<b>(Vetta & lago \d+)</b>"),
        (
            "/achievements",
            {"status": "unlocked", "q": "Vetta & lago", "season": ""},
            r"<b>(Vetta & lago \d+)</b>",
        ),
        ("/collections", {"season": "Estate & mare"}, r">(Gruppo \d+)</a>"),
    ],
)
def test_pagination(api, path, params, pattern):
    if path == "/collections":
        for i in range(120):
            r = api.post(
                "/api/v1/collections", json={"name": f"Gruppo {i}", "season": "Estate & mare"}
            )
            assert r.status_code == 201, r.text
    else:
        c = group(api)
        for i in range(120):
            a = add(api, c, f"Vetta & lago {i}")
            r = api.post(
                f"/api/v1/achievements/{a}/unlock",
                json={
                    "confirmed": True,
                    "idempotency_key": f"pagina-{i:03}",
                    "occurred_on": "2024-01-01",
                },
            )
            assert r.status_code == 200, r.text
        add(api, c, "Escluso")

    def names(page):
        assert page.status_code == 200, page.text
        assert "Escluso" not in page.text
        return re.findall(pattern, unescape(page.text))

    first = api.get(path, params=params)
    assert link(first, "← Indietro") is None
    second = api.get(path + link(first, "Avanti →"))
    third = api.get(path + link(second, "Avanti →"))
    assert link(third, "Avanti →") is None
    pages = [names(p) for p in (first, second, third)]
    assert [len(p) for p in pages] == [50, 50, 20]
    assert len({name for p in pages for name in p}) == 120
    back = api.get(path + link(third, "← Indietro"))
    assert names(back) == pages[1]
    back = api.get(path + link(back, "← Indietro"))
    assert names(back) == pages[0]
    assert link(back, "← Indietro") is None
