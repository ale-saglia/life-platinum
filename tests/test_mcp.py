from conftest import add, second, token


def rpc(api, headers, method, params):
    r = api.post(
        "/mcp",
        headers=headers | {"Accept": "application/json, text/event-stream"},
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
    )
    assert r.status_code == 200, r.text
    assert "result" in r.json(), r.text
    return r.json()["result"]


def test_mcp(api):
    assert api.post("/mcp", json={}).status_code == 401
    rw = token(api)
    ro = token(api, "read")
    assert (
        rpc(
            api,
            rw,
            "initialize",
            {
                "protocolVersion": "2025-11-25",
                "capabilities": {},
                "clientInfo": {"name": "pytest", "version": "1"},
            },
        )["serverInfo"]["name"]
        == "Life Platinum"
    )
    tools = rpc(api, rw, "tools/list", {})["tools"]
    assert len(tools) == 13

    def call(headers, name, **args):
        return rpc(api, headers, "tools/call", {"name": name, "arguments": args})

    assert call(ro, "create_collection", data={"name": "Test"})["isError"]
    c = call(rw, "create_collection", data={"name": "Test"})["structuredContent"]["id"]
    id = add(api, c, "Riservato", hidden=True)
    assert "Riservato" not in str(call(ro, "list_achievements"))
    assert call(ro, "get_achievement", id=id)["structuredContent"]["masked"]
    assert (
        call(
            rw,
            "unlock_achievement",
            id=id,
            data={"confirmed": True, "idempotency_key": "my-unlock"},
        )["structuredContent"]["title"]
        == "Riservato"
    )
    second(api)
    other = token(api)
    assert call(other, "get_achievement", id=id)["isError"]
    assert call(other, "update_collection", id=c, data={"name": "altro"})["isError"]
    assert call(other, "get_history")["structuredContent"]["total"] == 0
    assert call(ro, "get_stats")["structuredContent"]["unlocked"] == 1


def test_mcp_scope_revocation_and_progress(api, monkeypatch):
    from app import config

    rw = token(api)

    def call(name, **args):
        return rpc(api, rw, "tools/call", {"name": name, "arguments": args})["structuredContent"]

    c = call("create_collection", data={"name": "Test"})["id"]
    id = call(
        "create_achievement",
        data={
            "collection_id": c,
            "title": "Test",
            "criterion": "Test",
            "rarity": "silver",
            "type": "count",
            "target": 3,
        },
    )["id"]
    for _ in range(2):
        assert (
            call("record_progress", id=id, data={"delta": 2, "idempotency_key": "a-unique-key"})[
                "progress"
            ]
            == 2
        )
    assert call("get_history")["items"][0]["source"] == "mcp"
    cred = next(c for c in api.get("/api/v1/credentials").json() if c["scope"] == "write")
    api.delete("/api/v1/credentials/" + cred["id"])
    assert api.post("/mcp", headers=rw, json={}).status_code == 401
    monkeypatch.setattr(config, "MCP_ENABLED", False)
    assert api.post("/mcp", headers=token(api), json={}).status_code == 404


def test_oauth_resource(api, monkeypatch):
    import time
    from types import SimpleNamespace

    import jwt
    from cryptography.hazmat.primitives.asymmetric import rsa

    from app import auth, config

    user = api.get("/api/v1/me").json()
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    issuer = "https://issuer.example.org"
    monkeypatch.setattr(config, "ISSUER", issuer)
    monkeypatch.setattr(auth, "subjects", {"subject": user["id"]})
    monkeypatch.setattr(
        auth,
        "jwks",
        SimpleNamespace(get_signing_key_from_jwt=lambda _: SimpleNamespace(key=key.public_key())),
    )

    def headers(**changes):
        now = int(time.time())
        claims = {
            "iat": now,
            "exp": now + 120,
            "sub": "subject",
            "scope": "life:read",
            "aud": config.ORIGIN + "/mcp",
            "iss": issuer,
        }
        return {"Authorization": "Bearer " + jwt.encode(claims | changes, key, algorithm="RS256")}

    result = rpc(api, headers(), "tools/call", {"name": "get_profile", "arguments": {}})
    assert result["structuredContent"]["profile"]["id"] == user["id"]
    for bad in [
        headers(aud="different"),
        headers(iss="other"),
        headers(exp=1),
        headers(sub="other"),
    ]:
        assert api.post("/mcp", headers=bad, json={}).status_code == 401
    assert api.post("/mcp", headers=headers(scope="other"), json={}).status_code == 403
