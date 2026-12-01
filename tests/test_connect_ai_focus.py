"""0.2.1: diagram connections and the AI draft for one Entity (CDM, then optionally LDM/PDM)."""
import json
from pathlib import Path

import pytest

SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "HelicopterAvionics_sample.face"


class FakeClient:
    def __init__(self, drafts):
        self.drafts, self.calls, self.prompts = drafts, 0, []

    def tags(self):
        return [{"name": "fake"}]

    def chat(self, model, messages, fmt=None, options=None, on_token=None, cancel=None):
        self.prompts.append(messages[-1]["content"])
        d = self.drafts[min(self.calls, len(self.drafts) - 1)]
        self.calls += 1
        return d if isinstance(d, str) else json.dumps(d)


@pytest.fixture
def fake():
    return FakeClient([])


@pytest.fixture
def client(home, fake):
    from starlette.testclient import TestClient
    from facemodeler.api import create_app
    return TestClient(create_app(home, ai_client_factory=lambda: fake))


@pytest.fixture
def helo(client):
    with open(SAMPLE, "rb") as f:
        r = client.post("/api/projects/import", files={"file": ("s.face", f)},
                        data={"title": "Helo", "kind": "DSDM", "sdm": "FACE_3.1_Shared_Data_Model_v3.1.10.face.xml"})
    pid = r.json()["project"]["id"]
    P = f"/api/projects/{pid}"
    idx = {}

    def walk(n):
        idx[(n["type"], n.get("label"))] = n["id"]
        for k in n.get("children", []):
            walk(k)
    walk(client.get(f"{P}/tree").json()["root"])
    return P, idx


def sse_result(resp):
    for block in resp.text.split("\n\n"):
        for line in block.splitlines():
            if line.startswith("data:"):
                ev = json.loads(line[5:].strip())
                if ev["type"] == "result":
                    return ev["data"]
                if ev["type"] == "error":
                    raise AssertionError(ev["message"])
    raise AssertionError("no result event")


def test_connect_options_conceptual(client, helo):
    P, idx = helo
    eng, av = idx[("conceptual.Entity", "Engine")], idx[("conceptual.Entity", "AirVehicle")]
    asc = idx[("conceptual.Association", "EngineInstallation")]
    acts = {o["action"] for o in client.get(f"{P}/connect-options", params={"source": eng, "target": av}).json()}
    assert acts == {"composition", "association", "specializes"}
    # Entity -> Association: the Entity can join it as a Participant
    opts = client.get(f"{P}/connect-options", params={"source": eng, "target": asc}).json()
    part = [o for o in opts if o["action"] == "participant"]
    assert part == [{"action": "participant", "owner": asc, "type": eng}]
    assert "specializes" not in {o["action"] for o in opts}  # Entity does not specialize an Association
    # self-connection: only a (recursive) Composition
    assert [o["action"] for o in client.get(f"{P}/connect-options", params={"source": eng, "target": eng}).json()] == ["composition"]
    # no specializes cycle
    client.post(f"{P}/commands", json={"commands": [{"op": "update", "id": eng, "refs": {"specializes": [av]}}]})
    acts = {o["action"] for o in client.get(f"{P}/connect-options", params={"source": av, "target": eng}).json()}
    assert "specializes" not in acts


def test_connect_options_logical_realize_participant(client, helo):
    P, idx = helo
    l_asc = idx[("logical.Association", "EngineInstallation")]
    l_eng = idx[("logical.Entity", "Engine")]
    l_av = idx[("logical.Entity", "AirVehicle")]
    d = client.get(f"{P}/elements/{l_asc}").json()
    l_part = next(c for c in d["children"]["participant"] if c["rolename"] == "engine")
    cs = client.get(f"{P}/cascade/{l_part['id']}").json()
    client.post(f"{P}/commands", json={"commands": cs["cascade"]})
    opts = client.get(f"{P}/connect-options", params={"source": l_eng, "target": l_asc}).json()
    assert [(o["action"], o["owner"], o["rolename"], o["kind"]) for o in opts] == [("realize", l_asc, "engine", "Participant")]
    # nothing in CDM types an AirVehicle Characteristic with Engine -> nothing to realize at LDM
    assert client.get(f"{P}/connect-options", params={"source": l_av, "target": l_eng}).json() == []
    o = opts[0]
    r = client.post(f"{P}/scaffold", json={"action": "char", "entity": o["owner"], "realizes": o["realizes"], "typeId": o["type"]}).json()
    assert r["counts"]["error"] == 0


def test_diagram_participant_edges_carry_multiplicities(client, helo):
    P, _ = helo
    d = client.get(f"{P}/diagram", params={"level": "conceptual"}).json()
    parts = [e for e in d["edges"] if e["kind"] == "participant"]
    assert parts and all(e["mult"] and e["source"] for e in parts)
    assert any(n["assoc"] for n in d["nodes"])


def test_ai_draft_for_one_entity_through_pdm(client, helo, fake):
    P, idx = helo
    pkg = client.get(f"{P}/tree").json()["packages"]["conceptual"]
    ident = client.get(f"{P}/candidates", params={"feature": "type", "type": "conceptual.Composition", "parent": pkg, "q": "Identifier"}).json()[0]
    r = client.post(f"{P}/commands", json={"commands": [
        {"op": "create", "type": "conceptual.Entity", "parent": pkg, "feature": "element", "id": "$r",
         "attrs": {"name": "MainRotor", "description": "Main rotor: rotational speed and shaft torque."}},
        {"op": "create", "type": "conceptual.Composition", "parent": "$r", "feature": "composition",
         "attrs": {"rolename": "identifier", "lowerBound": 1, "upperBound": 1}, "refs": {"type": [ident["id"]]}}]}).json()
    rotor = r["mapping"]["$r"]
    # the model calls it "Rotor": the first proposed Entity is taken as the target
    fake.drafts = [{"entities": [{"name": "Rotor", "description": "The main rotor.", "characteristics": [
        {"rolename": "identifier", "observable": "Identifier"},
        {"rolename": "rotationRate", "observable": "AngularVelocity"},
        {"rolename": "shaftTorque", "observable": "Torque"}]}], "associations": [], "newObservables": []}]
    res = sse_result(client.post(f"{P}/ai/propose", json={"description": "Main rotor: rotational speed and shaft torque.", "focus": rotor}))
    assert "TARGET ENTITY" in fake.prompts[0] and "MainRotor" in fake.prompts[0]
    item = res["items"][0]
    assert item["extend"] and item["exists"] == rotor
    chars = {c["rolename"]: c for c in item["characteristics"]}
    assert chars["identifier"]["accepted"] is False and chars["identifier"]["skip"]  # already present
    assert chars["rotationRate"]["accepted"] and chars["shaftTorque"]["accepted"]
    assert res["errors"] == 0
    r = client.post(f"{P}/ai/apply", json={"proposal": res["proposal"], "focus": rotor, "includeLogical": True, "includePlatform": True}).json()
    assert r["targets"] == [rotor] and r["counts"]["error"] == 0, client.get(f"{P}/validation").json()["problems"][:3]
    sl = client.get(f"{P}/slice/{rotor}").json()
    assert sorted(x["conceptual"]["rolename"] for x in sl["rows"]) == ["identifier", "rotationRate", "shaftTorque"]
    L = sl["logical"][0]
    assert all(L["chars"].get(x["conceptual"]["id"]) for x in sl["rows"])
    Pl = L["platform"][0]
    assert all(Pl["chars"].get(lc["id"]) for v in L["chars"].values() for lc in v)


def test_ai_draft_completes_an_existing_logical_entity(client, helo, fake):
    P, idx = helo
    eng = idx[("conceptual.Entity", "Engine")]
    fake.drafts = [{"entities": [{"name": "Engine", "description": "x", "characteristics": [
        {"rolename": "oilPressure", "observable": "Pressure"}, {"rolename": "torque", "observable": "Torque"}]}],
        "associations": [], "newObservables": []}]
    res = sse_result(client.post(f"{P}/ai/propose", json={"description": "engine oil pressure", "focus": eng}))
    chars = {c["rolename"]: c for c in res["items"][0]["characteristics"]}
    assert chars["torque"]["accepted"] is False  # rolename already present
    r = client.post(f"{P}/ai/apply", json={"proposal": res["proposal"], "focus": eng, "includeLogical": True}).json()
    assert r["counts"]["error"] == 0
    sl = client.get(f"{P}/slice/{eng}").json()
    assert len(sl["logical"]) == 1  # completed, not duplicated
    ff = next(x["conceptual"] for x in sl["rows"] if x["conceptual"]["rolename"] == "oilPressure")
    assert sl["logical"][0]["chars"].get(ff["id"])
