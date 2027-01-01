from conftest import add, group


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
