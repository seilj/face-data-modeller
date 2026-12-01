"""Phase 2: rule engine – SDM self-check, catalogue integrity, pass/fail fixtures per rule."""
import pytest

from facemodeler.rules import RULES, validate
from facemodeler.scaffold import Planner

from helpers import codes, run, sdm_id, ws_with


def test_sdm_self_check_has_no_findings(sdm_model):
    from facemodeler.model.workspace import Workspace
    res = validate(Workspace(sdm_model, None))
    assert res["counts"] == {"error": 0, "warning": 0, "info": 0}, res["problems"][:3]


def test_catalogue_maps_every_ocl_invariant_once():
    ocl = [r for r in RULES if r.category == "ocl"]
    assert len(ocl) == 103
    keys = [(r.context, r.inv) for r in ocl]
    assert len(keys) == len(set(keys))
    assert len({r.code for r in RULES}) == len(RULES)
    assert all(r.source and r.ko and r.en for r in RULES)


@pytest.fixture()
def base(sdm_model):
    """Valid C→L→P model: Aircraft{identifier, speed, position}, Engine{identifier, torque}, Installed(Aircraft, Engine)."""
    ws, pk = ws_with(sdm_model)
    O = lambda n: sdm_id(ws, "conceptual.Observable", n)  # noqa: E731
    m = run(ws, [
        {"op": "create", "type": "conceptual.Entity", "parent": pk["conceptual"], "feature": "element", "id": "$A", "attrs": {"name": "Aircraft", "description": "d"}},
        {"op": "create", "type": "conceptual.Composition", "parent": "$A", "feature": "composition", "id": "$Aid", "attrs": {"rolename": "identifier"}, "refs": {"type": O("Identifier")}},
        {"op": "create", "type": "conceptual.Composition", "parent": "$A", "feature": "composition", "id": "$Asp", "attrs": {"rolename": "speed"}, "refs": {"type": O("Speed")}},
        {"op": "create", "type": "conceptual.Composition", "parent": "$A", "feature": "composition", "id": "$Apo", "attrs": {"rolename": "position"}, "refs": {"type": O("Position")}},
        {"op": "create", "type": "conceptual.Entity", "parent": pk["conceptual"], "feature": "element", "id": "$E", "attrs": {"name": "Engine", "description": "d"}},
        {"op": "create", "type": "conceptual.Composition", "parent": "$E", "feature": "composition", "id": "$Eid", "attrs": {"rolename": "identifier"}, "refs": {"type": O("Identifier")}},
        {"op": "create", "type": "conceptual.Composition", "parent": "$E", "feature": "composition", "id": "$Etq", "attrs": {"rolename": "torque"}, "refs": {"type": O("Torque")}},
        {"op": "create", "type": "conceptual.Association", "parent": pk["conceptual"], "feature": "element", "id": "$S", "attrs": {"name": "Installed", "description": "d"}},
        {"op": "create", "type": "conceptual.Composition", "parent": "$S", "feature": "composition", "attrs": {"rolename": "identifier"}, "refs": {"type": O("Identifier")}},
        {"op": "create", "type": "conceptual.Participant", "parent": "$S", "feature": "participant", "id": "$P1", "attrs": {"rolename": "aircraft"}, "refs": {"type": "$A"}},
        {"op": "create", "type": "conceptual.Participant", "parent": "$S", "feature": "participant", "id": "$P2", "attrs": {"rolename": "engine", "upperBound": "2"}, "refs": {"type": "$E"}},
    ])
    pl = Planner(ws, pk, {"precision.real": 0.01})
    for k in ("$A", "$E", "$S"):
        pl.logical_entity(ws.get(m[k]))
    m.update({"L" + k: v for k, v in run(ws, pl.plan.commands).items()})
    for k in ("$A", "$E", "$S"):
        le = next(e for e in ws.realized_by(m[k]) if e.is_kind("logical.Entity"))
        m["L" + k] = le.id
    pl = Planner(ws, pk, {"precision.real": 0.01})
    for k in ("$A", "$E", "$S"):
        pl.platform_entity(ws.get(m["L" + k]))
    run(ws, pl.plan.commands)
    for k in ("$A", "$E", "$S"):
        m["P" + k] = next(e.id for e in ws.realized_by(m["L" + k]) if e.is_kind("platform.Entity"))
    m["pk"] = pk
    m["O"] = O
    return ws, m


def errs(ws, settings=None):
    res = validate(ws, settings or {})
    return res["problems"]


def test_base_model_is_clean(base):
    ws, m = base
    probs = errs(ws)
    assert [p for p in probs if p["severity"] != "info"] == [], probs


def L(ws, m, key, rolename):
    le = ws.get(m["L" + key])
    return next(c for c in le.children("composition") if c.attrs["rolename"] == rolename)


def Pc(ws, m, key, rolename):
    pe = ws.get(m["P" + key])
    return next(c for c in pe.children("composition") if c.attrs["rolename"] == rolename)


CASES = {
    # code: mutation(ws, m) -> list of commands
    "DM01": lambda ws, m: [{"op": "update", "id": m["$A"], "attrs": {"name": "항공기"}}],
    "DM02": lambda ws, m: [{"op": "create", "type": "conceptual.Observable", "parent": m["pk"]["conceptual"], "feature": "element", "attrs": {"name": "Foo"}}],
    "DM03": lambda ws, m: [{"op": "update", "id": m["pk"]["logical"], "attrs": {"name": ws.get(m["pk"]["conceptual"]).name.upper()}}],
    "C01": lambda ws, m: [{"op": "update", "id": m["$E"], "attrs": {"name": "speed"}}],  # clashes with SDM Observable 'Speed'
    "C02": lambda ws, m: [{"op": "update", "id": m["$Asp"], "attrs": {"rolename": "position"}}],
    "C03": lambda ws, m: [{"op": "update", "id": m["$Asp"], "refs": {"specializes": m["$Etq"]}}],
    "C04": lambda ws, m: [{"op": "update", "id": m["$A"], "refs": {"specializes": m["$E"]}}, {"op": "update", "id": m["$E"], "refs": {"specializes": m["$A"]}}],
    "C05": lambda ws, m: [{"op": "create", "type": "conceptual.Entity", "parent": m["pk"]["conceptual"], "feature": "element", "attrs": {"name": "Empty"}}],
    "C06": lambda ws, m: [{"op": "delete", "id": m["$P2"]}],
    "C07": lambda ws, m: [{"op": "update", "id": m["$Asp"], "attrs": {"rolename": "1speed"}}],
    "C08": lambda ws, m: [{"op": "update", "id": m["$Asp"], "attrs": {"lowerBound": "3", "upperBound": "2"}}],
    "C09": lambda ws, m: [{"op": "update", "id": m["$Asp"], "attrs": {"upperBound": "0"}}],
    "C10": lambda ws, m: [{"op": "update", "id": m["$Asp"], "attrs": {"lowerBound": "-2"}}],
    "C15": lambda ws, m: [{"op": "update", "id": m["$P1"], "attrs": {"rolename": ""}}],
    "C16": lambda ws, m: [{"op": "create", "type": "conceptual.CharacteristicPathNode", "parent": m["$P1"], "feature": "path", "refs": {"projectedCharacteristic": m["$Etq"]}}],
    "L03": lambda ws, m: [{"op": "update", "id": L(ws, m, "$A", "speed").id, "refs": {"realizes": m["$Etq"]}}],
    "L13": lambda ws, m: [{"op": "update", "id": L(ws, m, "$A", "speed").id, "refs": {"type": sdm_id(ws, "logical.Measurement", "Temperature_Meas")}}],
    "L14": lambda ws, m: [{"op": "update", "id": L(ws, m, "$A", "speed").id, "attrs": {"upperBound": "5"}}],
    "G09": lambda ws, m: [{"op": "update", "id": L(ws, m, "$A", "speed").id, "attrs": {"upperBound": "-1"}}],
    "L04": lambda ws, m: [{"op": "create", "type": "logical.Composition", "parent": m["L$A"], "feature": "composition",
                            "attrs": {"rolename": "speedMach", "upperBound": "-1"},
                            "refs": {"type": sdm_id(ws, "logical.Measurement", "Speed_Mach_Meas"), "realizes": m["$Asp"]}}],
    "L07": lambda ws, m: [{"op": "update", "id": m["L$S"], "refs": {"realizes": m["$A"]}}],
    "MM01": lambda ws, m: [{"op": "delete", "id": m["L$E"]}],  # leaves dangling? -> refs removed -> MM03
    "MM03": lambda ws, m: [{"op": "update", "id": m["L$A"], "refs": {"realizes": None}}],
    "MM05": lambda ws, m: [{"op": "update", "id": m["$Asp"], "attrs": {"upperBound": "many"}}],
    "P13": lambda ws, m: [{"op": "update", "id": Pc(ws, m, "$A", "speed").id, "refs": {"type": Pc(ws, m, "$A", "identifier").ref("type")}}],
    "P16": lambda ws, m: [{"op": "update", "id": Pc(ws, m, "$A", "speed").id, "attrs": {"precision": None}}],
    "P32": lambda ws, m: [{"op": "create", "type": "platform.Long", "parent": m["pk"]["platform"], "feature": "element",
                            "attrs": {"name": "BadPos"}, "refs": {"realizes": sdm_id(ws, "logical.Measurement", "Position_ECEF_Meas")}}],
    "P29": lambda ws, m: [{"op": "create", "type": "platform.Struct", "parent": m["pk"]["platform"], "feature": "element",
                            "attrs": {"name": "BadVtu"}, "refs": {"realizes": sdm_id(ws, "logical.ValueTypeUnit", "RealMetersPerSecond") if any(e.name == "RealMetersPerSecond" for e in ws.of_kind("logical.ValueTypeUnit")) else ws.of_kind("logical.ValueTypeUnit")[0].id}}],
    "P30": lambda ws, m: [{"op": "create", "type": "platform.Sequence", "parent": m["pk"]["platform"], "feature": "element",
                            "attrs": {"name": "BadSeq"}, "refs": {"realizes": sdm_id(ws, "logical.Measurement", "Speed_Meas")}}],
    "L39": lambda ws, m: [{"op": "create", "type": "logical.Measurement", "parent": m["pk"]["logical"], "feature": "element",
                            "attrs": {"name": "NoAxes"}, "refs": {"realizes": m["O"]("Speed"), "measurementSystem": sdm_id(ws, "logical.MeasurementSystem", "Speed_MeasSys")}}],
    "G01": lambda ws, m: [{"op": "create", "type": "conceptual.Composition", "parent": m["$A"], "feature": "composition", "attrs": {"rolename": "groundSpeed"}, "refs": {"type": m["O"]("Speed")}}],
    "G03": lambda ws, m: [{"op": "delete", "id": m["$Eid"]}],
    "G07": lambda ws, m: [{"op": "create", "type": "conceptual.Composition", "parent": m["$E"], "feature": "composition", "attrs": {"rolename": "temp"}, "refs": {"type": m["O"]("Temperature")}}],
}


@pytest.mark.parametrize("code", sorted(CASES))
def test_rule_fails_on_violation(base, code):
    ws, m = base
    run(ws, CASES[code](ws, m))
    found = codes(errs(ws))
    if code == "MM01":
        assert "MM03" in found  # deletion removes refs (change propagation) -> required feature missing
    else:
        assert code in found, (code, found)


def test_entity_uniqueness_and_pitfall_fig25(base):
    """Vol3 Fig.25: logical RotaryWing/FixedWing realizing Aircraft with identical compositions."""
    ws, m = base
    O = m["O"]
    run(ws, [{"op": "create", "type": "conceptual.Entity", "parent": m["pk"]["conceptual"], "feature": "element", "id": "$X", "attrs": {"name": "Rotorcraft"}},
             {"op": "create", "type": "conceptual.Composition", "parent": "$X", "feature": "composition", "attrs": {"rolename": "identifier"}, "refs": {"type": O("Identifier")}},
             {"op": "create", "type": "conceptual.Composition", "parent": "$X", "feature": "composition", "attrs": {"rolename": "torque"}, "refs": {"type": O("Torque")}}])
    assert "G02" in codes(errs(ws))  # same identity as Engine
    le = ws.get(m["L$A"])
    from facemodeler.model import clone_element
    dup = clone_element(le, fresh_ids=True)
    dup.attrs["name"] = "RotaryWing"
    ws.user.insert(ws.get(m["pk"]["logical"]), "element", dup)
    ws.invalidate()
    assert "G04" in codes(errs(ws), dup.id)


def test_multiple_realization_fig24_is_valid(base):
    """Vol3 Fig.24: speed realized twice with different measurements and equal multiplicity."""
    ws, m = base
    run(ws, [{"op": "create", "type": "logical.Composition", "parent": m["L$A"], "feature": "composition",
              "attrs": {"rolename": "speedInAir"}, "refs": {"type": sdm_id(ws, "logical.Measurement", "Speed_Mach_Meas"), "realizes": m["$Asp"]}}])
    assert "L04" not in codes(errs(ws))


def test_optional_rules_can_be_disabled(base):
    ws, m = base
    run(ws, CASES["G01"](ws, m))
    assert "G01" in codes(errs(ws))
    assert "G01" not in codes(errs(ws, {"rule.singleObservable": False}))


def test_fixes_resolve_problems(base):
    ws, m = base
    run(ws, [{"op": "update", "id": L(ws, m, "$A", "speed").id, "attrs": {"upperBound": "5"}}])
    p = next(p for p in errs(ws) if p["code"] == "L14")
    run(ws, p["fix"]["commands"])
    assert "L14" not in codes(errs(ws))
