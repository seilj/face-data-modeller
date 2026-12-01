"""Build samples/HelicopterAvionics_sample.face (closure export) with the same code path the UI uses."""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from facemodeler.exporter import export_project  # noqa: E402
from facemodeler.scaffold import Planner  # noqa: E402
from facemodeler.sdm import SdmLibrary  # noqa: E402
from facemodeler.store import ProjectManager  # noqa: E402

home = Path(tempfile.mkdtemp())
pm = ProjectManager(home, SdmLibrary(home))
p = pm.create("HelicopterAvionics", "DSDM", description="Sample FACE DSDM: air vehicle and engines")
ws = p.ws
O = {o.name: o.id for o in ws.of_kind("conceptual.Observable")}
M = {m.name: m.id for m in ws.of_kind("logical.Measurement")}
cdm = p.package("conceptual").id
def comp(parent, role, obs, lo=1, up=1):
    return {"op": "create", "type": "conceptual.Composition", "parent": parent, "feature": "composition",
            "attrs": {"rolename": role, "lowerBound": lo, "upperBound": up}, "refs": {"type": O[obs]}}
r = p.execute("sample", [
    {"op": "create", "type": "conceptual.Entity", "parent": cdm, "feature": "element", "id": "$av",
     "attrs": {"name": "AirVehicle", "description": "A uniquely identifiable vehicle capable of atmospheric flight."},
     "refs": {"basisEntity": [next(b.id for b in ws.of_kind("conceptual.BasisEntity") if b.name == "Object")]}},
    comp("$av", "identifier", "Identifier"), comp("$av", "position", "Position"), comp("$av", "speed", "Speed"),
    comp("$av", "attitude", "Orientation"), comp("$av", "grossWeight", "Mass", 0, 1),
    {"op": "create", "type": "conceptual.Entity", "parent": cdm, "feature": "element", "id": "$en",
     "attrs": {"name": "Engine", "description": "A machine that converts fuel into shaft power."}},
    comp("$en", "identifier", "Identifier"), comp("$en", "torque", "Torque"), comp("$en", "rotationRate", "AngularVelocity"),
    comp("$en", "temperature", "Temperature"),
    {"op": "create", "type": "conceptual.Association", "parent": cdm, "feature": "element", "id": "$in",
     "attrs": {"name": "EngineInstallation", "description": "The engines installed on an air vehicle."}},
    comp("$in", "identifier", "Identifier"),
    {"op": "create", "type": "conceptual.Participant", "parent": "$in", "feature": "participant",
     "attrs": {"rolename": "vehicle", "sourceLowerBound": 1, "sourceUpperBound": 2}, "refs": {"type": "$av"}},
    {"op": "create", "type": "conceptual.Participant", "parent": "$in", "feature": "participant",
     "attrs": {"rolename": "engine", "sourceLowerBound": 0, "sourceUpperBound": 1}, "refs": {"type": "$en"}},
    {"op": "create", "type": "conceptual.Query", "parent": cdm, "feature": "element",
     "attrs": {"name": "VehicleEngineState", "description": "Air vehicle with its installed engines.",
               "specification": "SELECT AirVehicle.*, Engine.* FROM AirVehicle JOIN EngineInstallation ON "
                                "EngineInstallation.vehicle = AirVehicle JOIN Engine ON EngineInstallation.engine = Engine"}},
])
pk = {lvl: p.package(lvl).id for lvl in ("conceptual", "logical", "platform")}
pl = Planner(ws, pk)
for k in ("$av", "$en", "$in"):
    pl.logical_entity(ws.get(r.mapping[k]))
p.execute("L", pl.plan.commands)
lav = next(e for e in ws.realized_by(r.mapping["$av"]) if e.is_kind("logical.Entity"))
spd = next(c for c in ws.get(r.mapping["$av"]).children("composition") if c.attrs["rolename"] == "speed")
# Vol3 Fig.24: the same Speed characteristic measured two ways
p.execute("speed in Mach", [{"op": "create", "type": "logical.Composition", "parent": lav.id, "feature": "composition",
                             "attrs": {"rolename": "speedMach"}, "refs": {"type": M["Speed_Mach_Meas"], "realizes": spd.id}}])
pl = Planner(ws, pk)
for k in ("$av", "$en", "$in"):
    pl.platform_entity(next(e for e in ws.realized_by(r.mapping[k]) if e.is_kind("logical.Entity")))
p.execute("P", pl.plan.commands)
val = p.validation({})
data, rep = export_project(ws, {}, {}, "closure")
out = ROOT / "samples" / "HelicopterAvionics_sample.face"
out.parent.mkdir(exist_ok=True)
out.write_bytes(data)
print(out, rep["bytes"], "bytes; counts", val["counts"], "self-contained", rep["selfContained"])
for pr in val["problems"]:
    print(" ", pr["code"], pr["elementPath"], pr["message"]["en"])
