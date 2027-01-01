import json
from pathlib import Path

import pytest
from conftest import add, group, second, token

from app.portability import Backup, Goals

examples = Path(__file__).resolve().parents[1] / "examples"
api_base = "/api/v1/"


def example(name):
    return json.loads((examples / f"{name}.json").read_text(encoding="utf-8"))


def test_goals_round_trip(api):
    existing = add(api, group(api), "Original")
    data = example("goals")
    response = api.post(api_base + "import/goals", json=data)
    assert response.status_code == 201
    assert response.json()["total"] == 9
    assert not response.json()["unlocked"]
    assert api.get(api_base + "me").json()["display_name"] == "primo"
    assert api.get(api_base + "achievements/" + existing).json()["title"] == "Original"
    assert api.get(api_base + "history").json()["total"] == 0
    assert "Alba in rifugio" not in api.get(api_base + "achievements").text
    exported = api.get(api_base + "export/goals")
    assert "attachment" in exported.headers["Content-Disposition"]
    assert (
        Goals.model_validate(exported.json()).collections[1:]
        == Goals.model_validate(data).collections
    )
    second(api)
    assert api.get(api_base + "export/goals").json()["collections"] == []
    assert api.post(api_base + "import/goals", json=exported.json()).status_code == 201
    assert api.get(api_base + "achievements/" + existing).status_code == 404
    assert api.get(api_base + "export/goals").json() == exported.json()


def test_full_example_round_trip(api):
    data = example("backup")
    response = api.post(api_base + "import", json=data)
    assert response.status_code == 200
    assert response.json()["rarities"] == {"bronze": 2, "silver": 0, "gold": 1, "platinum": 1}
    assert api.get(api_base + "me").json()["login"] == "primo"
    goals = api.get(api_base + "export/goals").json()
    assert Goals.model_validate(goals) == Goals.model_validate(example("goals"))
    backup = api.get(api_base + "export").json()

    def normalized(raw):
        b = Backup.model_validate(raw)
        groups = {g.id: g.name for g in b.collections}
        items = {a.id: a.title for a in b.achievements}
        return (
            b.profile,
            [g.model_dump(exclude={"id"}) for g in b.collections],
            [
                (groups[a.collection_id], a.model_dump(exclude={"id", "collection_id"}))
                for a in b.achievements
            ],
            [
                (items[e.achievement_id], e.model_dump(exclude={"id", "achievement_id"}))
                for e in b.history
            ],
        )

    assert normalized(backup) == normalized(data)
    second(api)
    assert api.post(api_base + "import", json=backup).status_code == 200
    assert normalized(api.get(api_base + "export").json()) == normalized(data)


@pytest.mark.parametrize(
    "bad",
    [
        {"owner_id": "foreign"},
        {"collection_id": "foreign"},
        {"unlocked_at": "2026-03-01T10:00:00Z"},
        {"progress": 3},
        {"rarity": "platinum"},
    ],
)
def test_bad_goals_are_atomic(api, bad):
    data = example("goals")
    data["collections"][1]["achievements"][0].update(bad)
    assert api.post(api_base + "import/goals", json=data).status_code == 422
    assert api.get(api_base + "collections").json()["total"] == 1


def test_goals_private_and_active_only(api):
    data = example("goals")
    headers = token(api)
    assert api.post(api_base + "import/goals", json=data, headers=headers).status_code == 403
    assert api.get(api_base + "export/goals", headers=headers).status_code == 403
    assert (
        api.post(api_base + "import/goals", json=data, headers={"X-Life-CSRF": ""}).status_code
        == 403
    )
    archived_group = group(api)
    add(api, archived_group, "Old collection")
    api.patch(api_base + "collections/" + archived_group, json={"archived": True})
    active = group(api)
    old = add(api, active, "Old goal")
    api.patch(api_base + "achievements/" + old, json={"archived": True})
    assert api.get(api_base + "export/goals").json()["collections"] == [
        {
            "name": "Orizzonti",
            "description": "",
            "icon": "compass",
            "season": "2027",
            "achievements": [],
        }
    ]
