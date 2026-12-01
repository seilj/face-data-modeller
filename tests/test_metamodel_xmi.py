"""Phase 1: metamodel from EMOF + lossless .face I/O."""
import io
import time

import pytest

from facemodeler.metamodel import metamodel
from facemodeler.model import Element, Model, Raw
from facemodeler.xmi import FaceReadError, read_face, semantic_diff, write_face

from conftest import SDM_PATH


def test_metamodel_is_complete():
    mm = metamodel()
    uddl = [c for c in mm.classes.values() if c.package != "face"]
    assert len(uddl) == 121  # every ownedType of UDDL 1.1 Ch.7
    for c in mm.classes.values():
        for f in c.features.values():
            assert f.is_primitive or f.type in mm.classes, (c.key, f.name, f.type)
    m = mm.get("logical.Measurement")
    assert m.features["realizes"].type == "conceptual.Observable" and m.features["realizes"].lower == 1
    assert m.features["measurementSystem"].type == "logical.AbstractMeasurementSystem"
    assert mm.get("platform.Struct").features["member"].lower == 2
    assert mm.get("conceptual.Participant").features["sourceUpperBound"].default == "-1"
    assert mm.is_kind_of("conceptual.Association", "conceptual.Entity")
    assert "platform.Double" in mm.concrete_subtypes("platform.Number")
    assert mm.get("conceptual.Entity").xmi_type == "conceptual:Entity"


def test_sdm_roundtrip_is_lossless():
    t0 = time.perf_counter()
    model, report = read_face(SDM_PATH, readonly=True)
    load = time.perf_counter() - t0
    assert len(model.index) == 2530 and not report.unsupported and not report.duplicate_ids
    out = write_face(model)
    assert semantic_diff(SDM_PATH.read_bytes(), out) == []
    assert load < 2.0, f"SDM load took {load:.2f}s"


def test_output_is_deterministic():
    model, _ = read_face(SDM_PATH, readonly=True)
    assert write_face(model) == write_face(read_face(write_face(model))[0])


def test_multivalued_reference_order_preserved():
    model, _ = read_face(SDM_PATH, readonly=True)
    m = next(e for e in model.elements() if e.type == "logical.Measurement" and len(e.refs("measurementAxis")) == 3)
    again, _ = read_face(write_face(model))
    assert again.get(m.id).refs("measurementAxis") == m.refs("measurementAxis")


def test_new_elements_serialize_and_reread(project):
    ws = project.ws
    obs = next(o.id for o in ws.of_kind("conceptual.Observable") if o.name == "Speed")
    cdm = project.package("conceptual").id
    res = project.execute("x", [
        {"op": "create", "type": "conceptual.Entity", "parent": cdm, "feature": "element", "id": "$a", "attrs": {"name": "A"}},
        {"op": "create", "type": "conceptual.Composition", "parent": "$a", "feature": "composition", "id": "$c",
         "attrs": {"rolename": "speed"}, "refs": {"type": obs}},
        {"op": "create", "type": "conceptual.Association", "parent": cdm, "feature": "element", "id": "$s", "attrs": {"name": "S"}},
        {"op": "create", "type": "conceptual.Participant", "parent": "$s", "feature": "participant", "id": "$p",
         "attrs": {"rolename": "a"}, "refs": {"type": "$a"}},
        {"op": "create", "type": "conceptual.CharacteristicPathNode", "parent": "$p", "feature": "path",
         "refs": {"projectedCharacteristic": "$c"}},
    ])
    data = write_face(project.model)
    text = data.decode()
    assert '<composition xmi:type="conceptual:Composition"' in text
    assert '<path xmi:type="conceptual:CharacteristicPathNode"' in text
    assert 'lowerBound="1" upperBound="1"' in text  # defaults written explicitly
    again, rep = read_face(data)
    assert not rep.unsupported
    assert semantic_diff(data, write_face(again)) == []
    p = again.get(res.mapping["$p"])
    assert p.child("path").ref("projectedCharacteristic") == res.mapping["$c"]


def test_xxe_and_entities_are_refused(tmp_path):
    evil = b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]><x>&e;</x>'
    with pytest.raises(FaceReadError):
        read_face(evil)
    bomb = b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;">]><x>&b;</x>'
    with pytest.raises(FaceReadError):
        read_face(bomb)


def test_unknown_content_passes_through():
    src = b'''<?xml version="1.0" encoding="UTF-8"?>
<face:ArchitectureModel xmlns:face="http://www.opengroup.us/face/3.1" xmlns:xmi="http://www.omg.org/XMI"
  xmlns:datamodel="http://www.opengroup.us/datamodel/1.0" xmlns:uop="http://www.opengroup.us/face/uop/3.1"
  xmlns:platform="http://www.opengroup.us/datamodel/platform/1.0"
  xmi:version="2.0" xmi:id="r" name="R" description="">
  <dm xmi:type="datamodel:DataModel" xmi:id="d" name="D" description="">
    <pdm xmi:type="datamodel:PlatformDataModel" xmi:id="p" name="P" description="">
      <element xmi:type="platform:IDLStruct" xmi:id="old" name="Legacy"/>
    </pdm>
  </dm>
  <um xmi:type="uop:UoPModel" xmi:id="u" name="U"><element xmi:type="uop:UnitOfPortability" xmi:id="u1" name="X"/></um>
</face:ArchitectureModel>'''
    model, rep = read_face(src)
    assert {u["xmiType"] for u in rep.unsupported} == {"platform:IDLStruct", "uop:UoPModel"}
    assert isinstance(model.root.contents[-1], Raw)
    assert semantic_diff(src, write_face(model)) == []


def test_invalid_root_rejected():
    with pytest.raises(FaceReadError):
        read_face(b"<x/>")


_ = (Element, Model, io)
