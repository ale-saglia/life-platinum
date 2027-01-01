from concurrent.futures import ThreadPoolExecutor

from conftest import add, group, password, second, token

base = "/api/v1/"
a = base + "achievements/"
unlock = {"confirmed": True, "idempotency_key": "unlock-123", "occurred_on": "2024-01-01"}


def test_platinum(api):
    c = group(api)
    p = add(api, c, rarity="platinum")
    add(api, c, rarity="gold", required_for_platinum=False)
    assert api.get(a + p).json()["status"] == "locked"
    assert api.post(a + p + "/unlock", json=unlock).status_code == 409
    manual = add(api, c)
    count = add(api, c, rarity="silver", type="count", target=4)
    assert api.post(a + manual + "/unlock", json={"idempotency_key": "key-1111"}).status_code == 422
    assert api.post(a + manual + "/unlock", json=unlock).json()["achieved_on"] == "2024-01-01"
    path = a + count + "/progress"
    data = {"delta": 2, "idempotency_key": "first-key"}
    with ThreadPoolExecutor(max_workers=3) as pool:
        replies = list(pool.map(lambda _: api.post(path, json=data), range(3)))
    assert all(r.json()["progress"] == 2 for r in replies)
    assert api.post(path, json=data | {"delta": 1}).status_code == 409
    assert api.get(a + p).json()["status"] == "locked"
    assert (
        api.post(path, json={"value": 4, "idempotency_key": "next-key"}).json()["status"]
        == "unlocked"
    )
    assert api.get(a + p).json()["status"] == "unlocked"
    add(api, c)
    assert api.get(base + "stats").json()["seasons"]["2027"]["required"] == 3
    assert (
        api.post(
            a + count + "/corrections",
            json=unlock | {"value": 1, "idempotency_key": "correction1", "note": "errore"},
        ).json()["status"]
        == "in_progress"
    )
    assert api.get(a + p).json()["status"] == "unlocked"
    events = api.get(base + "history").json()
    assert events["total"] == 5 and events["items"][0]["event_type"] == "correction"


def test_secret_and_isolation(api):
    c = group(api)
    id = add(api, c, "Riservato", hidden=True, type="count", target=5)
    assert (
        api.post(
            a + id + "/progress",
            json={"delta": 1, "note": "Riservato", "idempotency_key": "secret-1"},
        ).status_code
        == 200
    )
    for url in (a[:-1], a + id, base + "stats", base + "history"):
        assert "Riservato" not in api.get(url).text
    assert api.get(a[:-1] + "?q=Riservato").json()["total"] == 0
    assert "Riservato" in api.get(a + id + "/manage").text
    assert api.get(base + "export", headers=token(api)).status_code == 403
    second(api)
    for url in (a + id, a + id + "/manage", base + "collections/" + c):
        assert api.get(url).status_code == 404
    assert api.patch(a + id, json={"title": "Altro"}).status_code == 404
    assert (
        api.post(
            a[:-1],
            json={"collection_id": c, "title": "Test", "criterion": "esempio", "rarity": "gold"},
        ).status_code
        == 404
    )
    assert api.get(base + "stats").json()["total"] == api.get(base + "history").json()["total"] == 0
    assert c not in api.get(base + "export").text
    assert (
        api.post(
            base + "users", json={"login": "terzo", "display_name": "terzo", "password": password}
        ).status_code
        == 403
    )


def test_backup(api):
    c = group(api)
    id = add(api, c)
    api.post(a + id + "/unlock", json=unlock | {"evidence_url": "https://example.org"})
    data = api.get(base + "export").json()
    assert api.post(base + "import", json=data).status_code == 409
    second(api)
    assert api.post(base + "import", json=data | {"owner_id": "altro"}).status_code == 422
    entry = data["history"][0]
    assert (
        api.post(
            base + "import", json=data | {"history": [entry | {"achievement_id": "altro"}]}
        ).status_code
        == 422
    )
    assert api.get(base + "collections").json()["total"] == 1
    assert api.post(base + "import", json=data).json()["unlocked"] == 1
    assert api.get(a + id).status_code == 404
    assert api.get(base + "history").json()["total"] == 1


def test_session_and_csrf(api):
    assert (
        api.post(
            base + "collections", json={"name": "x"}, headers={"Origin": "https://example.org"}
        ).status_code
        == 403
    )
    assert api.post(base + "logout", headers={"X-Life-CSRF": ""}).status_code == 403
    headers = token(api, "read")
    assert api.get(base + "me", headers=headers).status_code == 200
    assert api.post(base + "collections", json={"name": "x"}, headers=headers).status_code == 403
    cred = next(c for c in api.get(base + "credentials").json() if c["scope"] == "read")
    assert api.delete(base + "credentials/" + cred["id"]).status_code == 200
    assert api.get(base + "me", headers=headers).status_code == 401
    assert api.post(base + "logout").status_code == 200
    assert api.get(base + "me").status_code == 401


def test_archives_and_validation(api):
    c = group(api)
    id = add(api, c, type="count", target=2)
    assert api.patch(a + id, json={"target": 0}).status_code == 422
    assert (
        api.post(
            a + id + "/progress", json={"delta": -1, "idempotency_key": "invalid1"}
        ).status_code
        == 422
    )
    assert (
        api.post(
            a + id + "/progress",
            json={"value": 3, "idempotency_key": "invalid1", "occurred_on": "2999-01-01"},
        ).status_code
        == 422
    )
    assert api.patch(a + id, json={"archived": True}).status_code == 200
    assert api.get(base + "stats").json()["total"] == 0
    assert api.get(base + "achievements?archived=true").json()["items"][0]["id"] == id
    assert api.patch(a + id, json={"archived": False}).status_code == 200
    assert api.patch(base + "collections/" + c, json={"archived": True}).status_code == 200
    assert (
        api.post(a + id + "/progress", json={"delta": 1, "idempotency_key": "archived"}).status_code
        == 409
    )
    assert api.get(base + "achievements").json()["total"] == 0


def test_password_and_deletion(api):
    headers = token(api)
    new = password + "-changed"
    assert (
        api.post(base + "password", json={"password": password, "new_password": new}).status_code
        == 200
    )
    assert api.get(base + "me").status_code == 401
    assert api.get(base + "me", headers=headers).status_code == 401
    assert api.post(base + "login", json={"login": "primo", "password": new}).status_code == 200
    add(api, group(api))
    assert (
        api.request(
            "DELETE", base + "me", json={"password": new, "confirmation": "ELIMINA"}
        ).status_code
        == 200
    )
    assert api.get(base + "me").status_code == 401
    assert api.post(base + "login", json={"login": "primo", "password": new}).status_code == 401


def test_limits(api):
    assert api.post(base + "login", content="a" * 140000).status_code == 413
    for _ in range(14):
        assert (
            api.post(
                base + "login", json={"login": "primo", "password": password + "bad"}
            ).status_code
            == 401
        )
    assert (
        api.post(base + "login", json={"login": "primo", "password": password}).status_code == 429
    )
