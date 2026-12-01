"""Realization view workflow: per-level add/remove, type changes that keep lower levels consistent,
cascade delete, and type candidates kept in the SDM's package hierarchy."""
import pytest

ROOT_SAMPLE = "samples/HelicopterAvionics_sample.face"


@pytest.fixture
def client(home):
    from starlette.testclient import TestClient
    from facemodeler.api import create_app
    return TestClient(create_app(home))


@pytest.fixture
def helo(client):
    from pathlib import Path
    sample = Path(__file__).resolve().parents[1] / ROOT_SAMPLE
    with open(sample, "rb") as f:
        r = client.post("/api/projects/import", files={"file": ("s.face", f)},
                        data={"title": "Helo", "kind": "DSDM", "sdm": "FACE_3.1_Shared_Data_Model_v3.1.10.face.xml"})
    assert r.status_code == 200, r.text
    pid = r.json()["project"]["id"]
    P = f"/api/projects/{pid}"
    tree = client.get(f"{P}/tree").json()
    idx = {}

    def walk(n):
        idx[(n["type"], n.get("label"))] = n["id"]
        for k in n.get("children", []):
            walk(k)
    walk(tree["root"])
    return P, idx


def counts(client, P):
    return client.get(f"{P}/validation").json()["counts"]


def row(sl, rolename):
    return next(r["conceptual"] for r in sl["rows"] if r["conceptual"]["rolename"] == rolename)


def test_sample_is_clean_and_view_is_aligned(client, helo):
    P, idx = helo
    assert counts(client, P)["error"] == 0
    sl = client.get(f"{P}/slice/{idx[('conceptual.Entity', 'AirVehicle')]}").json()
    speed = row(sl, "speed")
    L = sl["logical"][0]
    # Vol.3 Fig.24: one CDM Characteristic realized twice with different Measurements
    assert sorted(x["rolename"] for x in L["chars"][speed["id"]]) == ["speed", "speedMach"]
    Pl = L["platform"][0]
    for lc in L["chars"][speed["id"]]:
        assert len(Pl["chars"][lc["id"]]) == 1 and Pl["chars"][lc["id"]][0]["numeric"]
    assert "speed" in sl["entity"]["rolenames"] and "speedMach" in L["rolenames"]


def test_candidate_tree_keeps_sdm_structure(client, helo):
    P, idx = helo
    t = client.get(f"{P}/candidate-tree", params={"feature": "type", "type": "conceptual.Composition",
                                                    "parent": idx[("conceptual.Entity", "AirVehicle")]}).json()
    roots = {r["id"]: r for r in t["roots"]}
    assert set(roots) == {"#user", "#sdm"}
    sdm = roots["#sdm"]
    # a single chain of packages is shown as one node, the grouping inside is preserved
    top = sdm["children"][0]
    assert top["kind"] == "package" and top["name"].endswith("Observables")
    assert all(k["kind"] == "package" for k in top["children"][:3])
    leaves = [x for k in top["children"] if k["kind"] != "item" for x in k["children"] if x["kind"] == "item"]
    assert any(x["name"] == "Temperature" and x["type"] == "conceptual.Observable" for x in leaves)
    # search keeps the ancestor path of each match
    q = client.get(f"{P}/candidate-tree", params={"feature": "type", "type": "conceptual.Composition",
                                                    "parent": idx[("conceptual.Entity", "AirVehicle")], "q": "Temperature"}).json()
    assert q["total"] == 2
    node = q["roots"][0]
    while node["kind"] != "item":
        node = node["children"][0]
    assert node["name"].startswith("Temperature")


def test_logical_type_candidates_follow_the_realized_observable(client, helo):
    P, idx = helo
    sl = client.get(f"{P}/slice/{idx[('conceptual.Entity', 'AirVehicle')]}").json()
    t = client.get(f"{P}/candidate-tree", params={"feature": "type", "type": "logical.Composition",
                                                    "realizes": row(sl, "speed")["id"]}).json()
    names = []

    def walk(n):
        if n["kind"] == "item":
            names.append((n["name"], n["type"], bool(n.get("detail"))))
        for k in n.get("children", []):
            walk(k)
    for r in t["roots"]:
        walk(r)
    assert sorted(names) == [("Speed_Mach_Meas", "logical.Measurement", True), ("Speed_Meas", "logical.Measurement", True)]


def test_add_per_level_with_automatic_types(client, helo):
    P, idx = helo
    av = idx[("conceptual.Entity", "AirVehicle")]
    temp = client.get(f"{P}/candidates", params={"feature": "type", "type": "conceptual.Composition", "parent": av, "q": "Temperature"}).json()[0]
    r = client.post(f"{P}/commands", json={"commands": [{"op": "create", "type": "conceptual.Composition", "parent": av, "feature": "composition",
                                                         "attrs": {"rolename": "outsideAirTemp", "lowerBound": 1, "upperBound": 1}, "refs": {"type": [temp["id"]]}}]})
    assert r.status_code == 200
    sl = client.get(f"{P}/slice/{av}").json()
    c = row(sl, "outsideAirTemp")
    L = sl["logical"][0]
    assert c["id"] not in L["chars"]
    # LDM: own rolename, Measurement chosen automatically (default for the Observable)
    r = client.post(f"{P}/scaffold", json={"action": "char", "entity": L["id"], "realizes": c["id"], "rolename": "oat"}).json()
    assert r["commandCount"] == 1 and not r["warnings"]
    sl = client.get(f"{P}/slice/{av}").json()
    lc = sl["logical"][0]["chars"][c["id"]][0]
    assert lc["rolename"] == "oat" and lc["type"]["metatype"] == "Measurement"
    # PDM: Table 4 platform type and default precision
    Pl = sl["logical"][0]["platform"][0]
    r = client.post(f"{P}/scaffold", json={"action": "char", "entity": Pl["id"], "realizes": lc["id"], "rolename": "oatC"}).json()
    assert not r["warnings"]
    sl = client.get(f"{P}/slice/{av}").json()
    pc = sl["logical"][0]["platform"][0]["chars"][lc["id"]][0]
    assert pc["rolename"] == "oatC" and pc["numeric"] and pc["precision"]
    assert counts(client, P)["error"] == 0


def test_retype_keeps_lower_levels_consistent(client, helo):
    P, idx = helo
    av = idx[("conceptual.Entity", "AirVehicle")]
    sl = client.get(f"{P}/slice/{av}").json()
    gw = row(sl, "grossWeight")
    temp = client.get(f"{P}/candidates", params={"feature": "type", "type": "conceptual.Composition", "parent": av, "q": "Temperature"}).json()[0]
    # only this one: LDM/PDM now realize the wrong Observable -> typeConsistentWithRealization errors
    r = client.post(f"{P}/scaffold", json={"action": "retype", "char": gw["id"], "typeId": temp["id"], "regenerate": False}).json()
    assert r["counts"]["error"] > 0
    client.post(f"{P}/undo")
    assert counts(client, P)["error"] == 0
    # with lower levels following: Measurement and PlatformDataType are re-chosen, rolenames kept
    r = client.post(f"{P}/scaffold", json={"action": "retype", "char": gw["id"], "typeId": temp["id"]}).json()
    assert r["counts"]["error"] == 0, client.get(f"{P}/validation").json()["problems"][:3]
    sl = client.get(f"{P}/slice/{av}").json()
    lc = sl["logical"][0]["chars"][gw["id"]][0]
    assert lc["rolename"] == "grossWeight" and lc["type"]["name"].startswith("Temperature")
    pc = sl["logical"][0]["platform"][0]["chars"][lc["id"]][0]
    assert pc["type"]["name"].startswith("Temperature")
    # one undo step restores everything
    client.post(f"{P}/undo")
    assert row(client.get(f"{P}/slice/{av}").json(), "grossWeight")["type"]["name"] == "Mass"


def test_cascade_delete_and_delete_only(client, helo):
    P, idx = helo
    av = idx[("conceptual.Entity", "AirVehicle")]
    sl = client.get(f"{P}/slice/{av}").json()
    speed = row(sl, "speed")
    cs = client.get(f"{P}/cascade/{speed['id']}").json()
    assert sorted((x["level"], x["name"]) for x in cs["realizers"]) == [
        ("logical", "speed"), ("logical", "speedMach"), ("platform", "speed"), ("platform", "speedMach")]
    assert cs["cascade"][-1] == {"op": "delete", "id": speed["id"]} and len(cs["cascade"]) == 5
    # delete only: the LDM characteristics stay as orphans and are reported
    r = client.post(f"{P}/commands", json={"commands": cs["only"]}).json()
    assert r["counts"]["error"] > 0
    sl = client.get(f"{P}/slice/{av}").json()
    assert sorted(x["rolename"] for x in sl["logical"][0]["orphans"]) == ["speed", "speedMach"]
    client.post(f"{P}/undo")
    # cascade: everything below goes too and the model stays valid
    r = client.post(f"{P}/commands", json={"commands": cs["cascade"]}).json()
    assert r["counts"]["error"] == 0
    sl = client.get(f"{P}/slice/{av}").json()
    assert not sl["logical"][0]["orphans"] and "speed" not in sl["logical"][0]["rolenames"]
    assert "speedMach" not in sl["logical"][0]["platform"][0]["rolenames"]


def test_entity_cascade_and_empty_realization(client, helo):
    P, idx = helo
    eng = idx[("conceptual.Entity", "Engine")]
    cs = client.get(f"{P}/cascade/{eng}").json()
    assert sorted(x["level"] for x in cs["realizers"]) == ["logical", "platform"]
    # Entity used as a Participant type: those references are reported, not cascaded
    assert any(x["metatype"] == "Participant" for x in cs["referrers"])
    # an empty LDM Entity can be created and filled one Characteristic at a time
    r = client.post(f"{P}/commands", json={"commands": [{"op": "create", "type": "conceptual.Entity", "parent": client.get(f"{P}/tree").json()["packages"]["conceptual"],
                                                         "feature": "element", "id": "$e", "attrs": {"name": "Rotor", "description": "Main rotor."}}]}).json()
    rid = r["mapping"]["$e"]
    r = client.post(f"{P}/scaffold", json={"action": "logical", "entity": rid, "empty": True}).json()
    assert r["commandCount"] == 1
    sl = client.get(f"{P}/slice/{rid}").json()
    assert sl["logical"][0]["name"] == "Rotor" and not sl["logical"][0]["chars"]
