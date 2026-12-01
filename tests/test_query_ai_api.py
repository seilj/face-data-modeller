"""Query grammar, AI pipeline (mock LLM), HTTP API end-to-end."""
import json

import pytest

from facemodeler.ai import AIService, convert, parse_json
from facemodeler.ai.ollama import OllamaError
from facemodeler.rules.query import check_query, parse_query

from helpers import sdm_id


@pytest.fixture()
def dogs(project):
    ws = project.ws
    O = lambda n: sdm_id(ws, "conceptual.Observable", n)  # noqa: E731
    cdm = project.package("conceptual").id
    project.execute("dogs", [
        {"op": "create", "type": "conceptual.Entity", "parent": cdm, "feature": "element", "id": "$p", "attrs": {"name": "Person"}},
        {"op": "create", "type": "conceptual.Composition", "parent": "$p", "feature": "composition", "attrs": {"rolename": "name"}, "refs": {"type": O("Identifier")}},
        {"op": "create", "type": "conceptual.Entity", "parent": cdm, "feature": "element", "id": "$d", "attrs": {"name": "Dog"}},
        {"op": "create", "type": "conceptual.Composition", "parent": "$d", "feature": "composition", "attrs": {"rolename": "age"}, "refs": {"type": O("Duration")}},
        {"op": "create", "type": "conceptual.Association", "parent": cdm, "feature": "element", "id": "$o", "attrs": {"name": "DogOwnership"}},
        {"op": "create", "type": "conceptual.Participant", "parent": "$o", "feature": "participant", "attrs": {"rolename": "owner"}, "refs": {"type": "$p"}},
        {"op": "create", "type": "conceptual.Participant", "parent": "$o", "feature": "participant", "attrs": {"rolename": "dog"}, "refs": {"type": "$d"}},
    ])
    return project


def test_query_grammar_examples(dogs):
    ws = dogs.ws
    ok = [
        "select age from Dog",
        "SELECT Person.*, Dog.* FROM Person JOIN DogOwnership ON DogOwnership.owner = Person JOIN Dog ON DogOwnership.dog = Dog",
        "SELECT DISTINCT Person.name AS n, Dog.age FROM Person JOIN DogOwnership ON DogOwnership.owner = Person "
        "JOIN Dog ON DogOwnership.dog = Dog WHERE Dog.age > Person.name ORDER BY n DESC",
        "select * from Dog d where exists (select * from Person)",
    ]
    for q in ok:
        assert check_query(ws, q, "conceptual") == [], q
    bad = {
        "Select age from Dog": "대문자",
        "SELECT age FROM Cat": "Entity",
        "SELECT wings FROM Dog": "Characteristic",
        "SELECT name FROM Person JOIN Dog ON Person.name = Dog": "JOIN",
        "SELECT age FROM Dog WHERE age = {Color:Red}": "Enumerated",
        "SELECT age FROM": "문법",
    }
    for q, needle in bad.items():
        probs = check_query(ws, q, "conceptual")
        assert probs and any(needle in p["ko"] for p in probs), (q, probs)
    assert parse_query("select a, b from X x").entities[0][1] == "x"


class FakeClient:
    def __init__(self, drafts):
        self.drafts = drafts
        self.calls = 0

    def tags(self):
        return [{"name": "fake"}]

    def chat(self, model, messages, fmt=None, options=None, on_token=None, cancel=None):
        d = self.drafts[min(self.calls, len(self.drafts) - 1)]
        self.calls += 1
        text = d if isinstance(d, str) else json.dumps(d)
        if on_token:
            on_token(text)
        return text


DRAFT_BAD = {"entities": [{"name": "비행체", "description": "x", "characteristics": [
    {"rolename": "speed", "observable": "Speed"}, {"rolename": "fuel", "observable": "FuelLevel"}]}], "associations": []}
DRAFT_OK = {"entities": [{"name": "AirVehicle", "description": "A vehicle.", "basisEntities": ["Object"], "characteristics": [
    {"rolename": "speed", "observable": "Speed"}, {"rolename": "mass", "observable": "Mass", "lower": 0, "upper": 1}]},
    {"name": "Engine", "description": "An engine.", "characteristics": [{"rolename": "torque", "observable": "Torque"}]}],
    "associations": [{"name": "EngineInstallation", "participants": [{"rolename": "vehicle", "entity": "AirVehicle"},
                                                                     {"rolename": "engine", "entity": "Engine", "upper": 2}]}],
    "newObservables": []}


def test_ai_propose_retries_until_clean(project, home):
    from facemodeler.config import Settings
    fake = FakeClient(["not json at all", DRAFT_BAD, DRAFT_OK])
    svc = AIService(Settings(home), home, lambda: fake)
    events = []
    res = svc.propose(project.ws, project.package("conceptual").id, "헬기", {}, {}, None, events.append)
    assert fake.calls == 3
    assert res["errors"] == 0
    names = [i["name"] for i in res["items"] if i["kind"] in ("entity", "association")]
    assert names == ["AirVehicle", "Engine", "EngineInstallation"]
    assert any(e["type"] == "stage" and e["stage"] == "retry" for e in events)
    # apply converts again deterministically; identifier is auto-added
    conv = convert(project.ws, res["proposal"], project.package("conceptual").id, {"autoIdentifier": True})
    r = project.execute("ai", conv["commands"])
    av = project.ws.get(r.mapping["$e0"])
    assert {c.attrs["rolename"] for c in av.children("composition")} == {"identifier", "speed", "mass"}
    assert project.validation({})["counts"]["error"] == 0


def test_ai_convert_repairs_and_rejection():
    assert parse_json("```json\n{\"a\": 1}\n```") == {"a": 1}


def test_ai_offline_is_graceful(project, home):
    from facemodeler.config import Settings
    s = Settings(home)
    s.values["ollama"]["url"] = "http://127.0.0.1:9"
    svc = AIService(s, home)
    st = svc.status()
    assert st["reachable"] is False and st["error"]["ko"]
    with pytest.raises(OllamaError):
        svc.propose(project.ws, project.package("conceptual").id, "x", {}, {})


# ---------------- HTTP API -----------------

@pytest.fixture()
def client(home):
    from starlette.testclient import TestClient
    from facemodeler.api import create_app
    return TestClient(create_app(home))


def test_api_end_to_end(client):
    c = client
    assert c.get("/").status_code == 200
    meta = c.get("/api/meta").json()
    assert len(meta["rules"]) >= 120
    p = c.post("/api/projects", json={"title": "Demo"}).json()
    pid = p["id"]
    pk = c.get(f"/api/projects/{pid}/tree").json()["packages"]
    sdm = p["sdm"]
    speed = next(x for x in c.get(f"/api/sdm/{sdm}/search", params={"q": "Speed", "types": "conceptual.Observable"}).json() if x["name"] == "Speed")
    r = c.post(f"/api/projects/{pid}/commands", json={"label": "a", "commands": [
        {"op": "create", "type": "conceptual.Entity", "parent": pk["conceptual"], "feature": "element", "id": "$a", "attrs": {"name": "Vehicle"}},
        {"op": "create", "type": "conceptual.Composition", "parent": "$a", "feature": "composition", "attrs": {"rolename": "speed"}, "refs": {"type": speed["id"]}}]})
    assert r.status_code == 200
    eid = r.json()["mapping"]["$a"]
    cands = c.get(f"/api/projects/{pid}/candidates", params={"type": "conceptual.Composition", "feature": "type", "q": "speed"}).json()
    assert cands[0]["name"] == "Speed"  # exact match ranks first
    r = c.post(f"/api/projects/{pid}/scaffold", json={"action": "chain", "entity": eid})
    assert r.status_code == 200 and r.json()["counts"]["error"] == 0
    sl = c.get(f"/api/projects/{pid}/slice/{eid}").json()
    cid = sl["rows"][0]["conceptual"]["id"]
    L = sl["logical"][0]
    assert [x["rolename"] for x in L["chars"][cid]] == ["speed"] and not L["orphans"]
    lid = L["chars"][cid][0]["id"]
    assert [x["rolename"] for x in L["platform"][0]["chars"][lid]] == ["speed"]
    assert c.get(f"/api/projects/{pid}/diagram", params={"level": "platform"}).json()["nodes"]
    f = c.get(f"/api/projects/{pid}/export/file")
    assert f.status_code == 200 and b"conceptual:Entity" in f.content
    assert c.get(f"/api/projects/{pid}/export/report.html").status_code == 200
    bad = c.post(f"/api/projects/{pid}/commands", json={"commands": [{"op": "update", "id": eid, "attrs": {"name": "한글"}}]})
    assert bad.status_code == 200
    assert c.get(f"/api/projects/{pid}/export/file").status_code == 409  # errors block export
    assert c.get(f"/api/projects/{pid}/export/file", params={"force": "true"}).status_code == 200
    assert c.post(f"/api/projects/{pid}/undo").json()["counts"]["error"] == 0
    imp = c.post("/api/projects/import", files={"file": ("x.face", f.content, "application/xml")}, data={"title": "Imp"})
    assert imp.status_code == 200 and imp.json()["report"]["strippedSdmElements"] > 0
    assert c.get("/api/projects/does-not-exist").status_code == 404
    assert c.post(f"/api/projects/{pid}/commands", json={"commands": [{"op": "update", "id": speed["id"], "attrs": {"name": "X"}}]}).status_code == 400
