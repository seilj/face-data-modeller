"""Small builders for rule fixtures."""
from __future__ import annotations

from facemodeler.metamodel.meta import NS_BY_PREFIX
from facemodeler.model import Element, Model
from facemodeler.model.workspace import Workspace
from facemodeler.store.commands import apply_commands
from facemodeler.store.project import new_architecture_model


def ws_with(sdm_model=None) -> tuple[Workspace, dict]:
    m = new_architecture_model("T")
    ws = Workspace(m, sdm_model)
    dm = m.data_models()[0]
    pk = {"conceptual": dm.child("cdm").id, "logical": dm.child("ldm").id, "platform": dm.child("pdm").id}
    return ws, pk


def run(ws, cmds):
    return apply_commands(ws, cmds).mapping


def sdm_id(ws, type_, name):
    for e in ws.of_kind(type_):
        if e.name == name:
            return e.id
    raise KeyError(name)


def codes(problems, element=None):
    return {p["code"] for p in problems if element is None or p["element"] == element}


_ = (Element, Model, NS_BY_PREFIX)
