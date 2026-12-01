"""Commands/undo, C→L→P scaffolding (Vol3 Table 4), export/import."""
import pytest

from facemodeler.exporter import export_project
from facemodeler.model.workspace import Workspace
from facemodeler.rules import validate
from facemodeler.scaffold import Planner, measurement_candidates
from facemodeler.store import CommandError
from facemodeler.xmi import read_face, semantic_diff, write_face

from helpers import codes, sdm_id


def obs(project, name):
    return sdm_id(project.ws, "conceptual.Observable", name)


def test_commands_atomic_rollback_and_readonly(project):
    cdm = project.package("conceptual").id
    before = write_face(project.model)
    with pytest.raises(CommandError):
        project.execute("bad", [
            {"op": "create", "type": "conceptual.Entity", "parent": cdm, "feature": "element", "id": "$a", "attrs": {"name": "A"}},
            {"op": "create", "type": "conceptual.Composition", "parent": "$a", "feature": "composition", "refs": {"type": cdm}},
        ])
    assert write_face(project.model) == before  # rolled back
    sdm_obs = obs(project, "Speed")
    with pytest.raises(CommandError) as ei:
        project.execute("x", [{"op": "update", "id": sdm_obs, "attrs": {"name": "Hacked"}}])
    assert "SDM" in ei.value.ko
    with pytest.raises(CommandError):  # abstract type
        project.execute("x", [{"op": "create", "type": "conceptual.Element", "parent": cdm, "feature": "element"}])
    with pytest.raises(CommandError):  # wrong level in package
        project.execute("x", [{"op": "create", "type": "logical.Entity", "parent": cdm, "feature": "element"}])


def test_undo_redo_restores_exact_state(project):
    cdm = project.package("conceptual").id
    s0 = write_face(project.model)
    r = project.execute("a", [{"op": "create", "type": "conceptual.Entity", "parent": cdm, "feature": "element", "id": "$a", "attrs": {"name": "A"}},
                              {"op": "create", "type": "conceptual.Composition", "parent": "$a", "feature": "composition", "attrs": {"rolename": "speed"}, "refs": {"type": obs(project, "Speed")}}])
    s1 = write_face(project.model)
    project.execute("del", [{"op": "delete", "id": r.mapping["$a"]}])
    project.undo()
    assert write_face(project.model) == s1
    project.undo()
    assert write_face(project.model) == s0
    project.redo()
    project.redo()
    assert project.ws.get(r.mapping["$a"]) is None
    # reload from disk after autosave
    m, _ = read_face(project.dir / "model.face")
    assert semantic_diff(write_face(m), write_face(project.model)) == []


def _entity(project, name, *observables):
    cdm = project.package("conceptual").id
    cmds = [{"op": "create", "type": "conceptual.Entity", "parent": cdm, "feature": "element", "id": "$e", "attrs": {"name": name}}]
    for i, o in enumerate(observables):
        cmds.append({"op": "create", "type": "conceptual.Composition", "parent": "$e", "feature": "composition",
                     "attrs": {"rolename": o[0].lower() + o[1:]}, "refs": {"type": obs(project, o)}})
    return project.execute("e", cmds).mapping["$e"]


def _pk(project):
    return {lvl: project.package(lvl).id for lvl in ("conceptual", "logical", "platform")}


def test_aircraft_scenario_c_l_p_zero_errors(project):
    e = _entity(project, "Aircraft", "Identifier", "Position", "Speed")
    pl = Planner(project.ws, _pk(project))
    pl.logical_entity(project.ws.get(e))
    project.execute("L", pl.plan.commands)
    le = next(x for x in project.ws.realized_by(e) if x.is_kind("logical.Entity"))
    pl = Planner(project.ws, _pk(project))
    pl.platform_entity(le)
    project.execute("P", pl.plan.commands)
    res = project.validation({})
    assert res["counts"]["error"] == 0 and res["counts"]["warning"] == 0, res["problems"]
    data, rep = export_project(project.ws, {}, {}, "closure")
    assert rep["selfContained"] and rep["counts"]["error"] == 0
    standalone, _ = read_face(data)
    r2 = validate(Workspace(standalone, None))
    assert r2["counts"]["error"] == 0


def test_table4_platform_shapes(project):
    ws = project.ws
    pl = Planner(ws, _pk(project))
    m = lambda n: ws.get(sdm_id(ws, "logical.Measurement", n))  # noqa: E731
    single = pl.platform_type(m("Speed_Meas"))  # 1 axis, 1 VTU -> Primitive
    multi = pl.platform_type(m("Position_ECEF_Meas"))  # 3 axes -> Struct with 3 members
    std = pl.platform_type(m("Position_UTMMGRS_Meas"))  # StandardMeasurementSystem -> Sequence
    res = project.execute("p", pl.plan.commands).mapping
    s, mu, sq = ws.get(res[single]), ws.get(res[multi]), ws.get(res[std])
    assert s.is_kind("platform.Primitive")
    assert mu.type == "platform.Struct" and len(mu.children("member")) == 3
    assert all(ws.get(x.ref("type")).ref("realizes") in m("Position_ECEF_Meas").refs("measurementAxis") for x in mu.children("member"))
    assert sq.type == "platform.Sequence"
    assert project.validation({})["counts"]["error"] == 0


def test_measurement_wizard_and_enumerated(project):
    ws = project.ws
    pl = Planner(ws, _pk(project))
    ms = ws.get(sdm_id(ws, "logical.MeasurementSystem", "Speed_MeasSys"))
    knots = next((v for v in ws.of_kind("logical.ValueTypeUnit") if "Knots" in v.name), None)
    msa = ms.refs("measurementSystemAxis")[0]
    mid = pl.measurement(ws.get(obs(project, "Speed")), ms, "Airspeed_Knots_Meas", "Indicated airspeed",
                         {msa: [knots.id]} if knots else {}, ["0 <= value <= 400"])
    r = project.execute("m", pl.plan.commands)
    meas = ws.get(r.mapping[mid])
    assert meas.type == "logical.Measurement" and len(meas.refs("measurementAxis")) == len(ms.refs("measurementSystemAxis"))
    assert meas.children("constraint")[0].attrs["constraintText"] == "0 <= value <= 400"
    assert any(c["id"] == meas.id for c in measurement_candidates(ws, obs(project, "Speed")))
    assert project.validation({})["counts"]["error"] == 0


def test_downselection_note_suppresses_completeness(project):
    e = _entity(project, "Sensor", "Identifier", "Temperature", "IndexOfRefraction")
    pl = Planner(project.ws, _pk(project))
    pl.logical_entity(project.ws.get(e))
    assert pl.plan.warnings  # IndexOfRefraction has no SDM measurement
    project.execute("L", pl.plan.commands)
    assert "G07" in codes(project.validation({})["problems"], e)
    ioR = next(c for c in project.ws.get(e).children("composition") if c.attrs["rolename"] == "indexOfRefraction")
    project.set_note("downselect", ioR.id, "not exchanged")
    assert "G07" not in codes(project.validation({})["problems"], e)


def test_import_strips_sdm_and_roundtrips(home, project):
    from facemodeler.sdm import SdmLibrary
    from facemodeler.store import ProjectManager
    _entity(project, "Aircraft", "Identifier", "Speed")
    data, _ = export_project(project.ws, {}, {}, "full")
    pm = ProjectManager(home, SdmLibrary(home))
    p2, rep = pm.import_face(data, "Imported", None)
    assert rep["strippedSdmElements"] > 1000
    assert len(p2.model.index) == len(project.model.index)
    assert p2.validation({})["counts"]["error"] == 0
