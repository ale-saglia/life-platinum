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
