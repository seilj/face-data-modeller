"""Python implementations of the OCL helper operations of UDDL 1.1 Chapter 8.

Each helper mirrors an OCL ``def:`` with the same name (snake_case).  OCL ``closure`` is
interpreted as including the source element (Eclipse OCL semantics), which is required for
``getAllCharacteristics`` to include the Entity's own characteristics.
"""
from __future__ import annotations

import re

from ..model import Element
from ..model.workspace import Workspace

IDENT_RE = re.compile(r"[a-zA-Z][_a-zA-Z0-9]*")


def is_valid_identifier(s: str | None) -> bool:
    """datamodel::Element::isValidIdentifier (UDDL §8.1)."""
    return bool(s) and IDENT_RE.fullmatch(s) is not None


def upper_lte(test: int, baseline: int) -> bool:
    """Characteristic::upperBound_LTE – is ``test`` at least as restrictive as ``baseline``."""
    if baseline == -1:
        return test >= baseline
    return test <= baseline


def lower(el: Element) -> int:
    return el.get_int("lowerBound", 1)


def upper(el: Element) -> int:
    return el.get_int("upperBound", 1)


def src_lower(el: Element) -> int:
    return el.get_int("sourceLowerBound", 0)


def src_upper(el: Element) -> int:
    return el.get_int("sourceUpperBound", -1)


def lvl(el: Element) -> str:
    return el.type.split(".", 1)[0]


def is_assoc(el: Element) -> bool:
    return el.type.endswith(".Association")


def is_entity(el: Element | None) -> bool:
    return el is not None and el.type in ("conceptual.Entity", "conceptual.Association", "logical.Entity",
                                          "logical.Association", "platform.Entity", "platform.Association")


# --- Entity ------------------------------------------------------------------------------

def spec_closure(ws: Workspace, entity: Element) -> list[Element]:
    """``self->closure(specializes)`` incl. self, cycle-safe, nearest first."""
    out: list[Element] = []
    cur: Element | None = entity
    seen: set[str] = set()
    while cur is not None and cur.id not in seen:
        seen.add(cur.id)
        out.append(cur)
        cur = ws.get(cur.ref("specializes"))
    return out


def proper_ancestors(ws: Workspace, entity: Element) -> list[Element]:
    """``self.specializes->closure(specializes)`` (excludes self unless cyclic)."""
    out: list[Element] = []
    cur = ws.get(entity.ref("specializes"))
    seen: set[str] = set()
    while cur is not None and cur.id not in seen:
        seen.add(cur.id)
        out.append(cur)
        cur = ws.get(cur.ref("specializes"))
    return out


def is_part_of_specialization_cycle(ws: Workspace, entity: Element) -> bool:
    return any(a.id == entity.id for a in proper_ancestors(ws, entity))


def local_chars(entity: Element) -> list[Element]:
    """Entity::getLocalCharacteristics (compositions, then participants)."""
    out = entity.children("composition")
    if is_assoc(entity):
        out = out + entity.children("participant")
    return out


def all_chars(ws: Workspace, entity: Element) -> list[Element]:
    """Entity::getAllCharacteristics – own + inherited, minus specialized ones.

    Platform ordering ("top-most" Entity first) is honoured for the platform level.
    """
    closure = spec_closure(ws, entity)
    if lvl(entity) == "platform":
        closure = list(reversed(closure))
    allc: list[Element] = []
    seen: set[str] = set()
    for e in closure:
        for c in local_chars(e):
            if c.id not in seen:
                seen.add(c.id)
                allc.append(c)
    specialized = {c.ref("specializes") for c in allc if c.ref("specializes")}
    return [c for c in allc if c.id not in specialized]


def get_basis_entities(ws: Workspace, entity: Element) -> list[str]:
    out: list[str] = []
    for e in spec_closure(ws, entity):
        out.extend(e.refs("basisEntity"))
    return out


def is_specialization_of(ws: Workspace, ce: Element | None, other: Element | None) -> bool:
    """ComposableElement::isSpecializationOf."""
    if ce is None or other is None or not is_entity(ce) or not is_entity(other):
        return False
    return any(a.id == other.id for a in proper_ancestors(ws, ce))


def containing_entity(char: Element) -> Element | None:
    p = char.parent
    return p if is_entity(p) else None


def specialized_by_anyone(ws: Workspace, entity: Element) -> bool:
    return bool(ws.referrers(entity.id, "specializes"))


# --- Characteristic --------------------------------------------------------------------

def char_is_specialization_of(ws: Workspace, c: Element, cp: Element | None) -> bool:
    """Characteristic::isSpecializationOf (closure includes self)."""
    if cp is None:
        return False
    cur: Element | None = c
    seen: set[str] = set()
    while cur is not None and cur.id not in seen:
        if cur.id == cp.id:
            return True
        seen.add(cur.id)
        cur = ws.get(cur.ref("specializes"))
    return False


def get_rolename(ws: Workspace, c: Element) -> str | None:
    """Characteristic::getRolename / Participant::getRolename."""
    if c.type.endswith(".Composition"):
        return c.attrs.get("rolename", "")
    return participant_rolename(ws, c)


def participant_rolename(ws: Workspace, p: Element, _depth: int = 0) -> str | None:
    rn = p.attrs.get("rolename", "") or ""
    if rn:
        return rn
    if _depth > 20:
        return None
    seq = path_sequence(ws, p)
    if p.child("path") is not None and seq and seq[-1].type.endswith("CharacteristicPathNode"):
        pc = ws.get(seq[-1].ref("projectedCharacteristic"))
        if pc is None:
            return None
        if pc.type.endswith(".Participant"):
            return participant_rolename(ws, pc, _depth + 1)
        return pc.attrs.get("rolename", "")
    return None


def get_type(ws: Workspace, c: Element) -> Element | None:
    """Characteristic::getType."""
    if c.type.endswith(".Composition"):
        return ws.get(c.ref("type"))
    return resolved_type(ws, c)


def get_realizes(ws: Workspace, c: Element) -> Element | None:
    return ws.get(c.ref("realizes"))


# --- Participant / PathNode ---------------------------------------------------------------

def projected(ws: Workspace, pn: Element) -> Element | None:
    """PathNode::getProjectedCharacteristic."""
    if pn.type.endswith("CharacteristicPathNode"):
        return ws.get(pn.ref("projectedCharacteristic"))
    return ws.get(pn.ref("projectedParticipant"))


def projects_participant(ws: Workspace, pn: Element) -> bool:
    if not pn.type.endswith("CharacteristicPathNode"):
        return False
    pc = ws.get(pn.ref("projectedCharacteristic"))
    return pc is not None and pc.type.endswith(".Participant")


def path_sequence(ws: Workspace, p: Element) -> list[Element]:
    """Participant::getPathSequence – depth-first pre-order closure over
    {projectedParticipant.path, node}."""
    out: list[Element] = []
    seen: set[str] = set()

    def visit(pn: Element | None):
        if pn is None or pn.id in seen:
            return
        seen.add(pn.id)
        out.append(pn)
        if projects_participant(ws, pn):
            pp = ws.get(pn.ref("projectedCharacteristic"))
            if pp is not None:
                visit(pp.child("path"))
        visit(pn.child("node"))

    visit(p.child("path"))
    return out


def has_cycle_in_path(ws: Workspace, p: Element) -> bool:
    return any((pc := projected(ws, pn)) is not None and pc.id == p.id for pn in path_sequence(ws, p))


def node_type(ws: Workspace, pn: Element) -> Element | None:
    """PathNode::getNodeType."""
    if pn.type.endswith("CharacteristicPathNode"):
        pc = ws.get(pn.ref("projectedCharacteristic"))
        if pc is None:
            return None
        if pc.type.endswith(".Participant"):
            return resolved_type(ws, pc)
        return ws.get(pc.ref("type"))
    pp = ws.get(pn.ref("projectedParticipant"))
    if pp is None:
        return None
    return pp.parent if pp.parent is not None and is_assoc(pp.parent) else None


def resolved_type(ws: Workspace, p: Element, _depth: int = 0) -> Element | None:
    """Participant::getResolvedType."""
    if _depth > 20 or has_cycle_in_path(ws, p):
        return None
    if p.child("path") is None:
        return ws.get(p.ref("type"))
    seq = path_sequence(ws, p)
    return node_type(ws, seq[-1]) if seq else None


def is_resolvable_from_entity(ws: Workspace, pn: Element, entity: Element | None) -> bool:
    if entity is None:
        return False
    if pn.type.endswith("CharacteristicPathNode"):
        pc = pn.ref("projectedCharacteristic")
        return any(c.id == pc for c in all_chars(ws, entity))
    pp = ws.get(pn.ref("projectedParticipant"))
    return pp is not None and pp.ref("type") == entity.id


def path_projected_ids(ws: Workspace, p: Element) -> list[str | None]:
    return [(pc.id if (pc := projected(ws, pn)) is not None else None) for pn in path_sequence(ws, p)]


def identity_contribution(ws: Workspace, c: Element) -> tuple:
    if c.type.endswith(".Composition"):
        return ("C", c.ref("type"), lower(c), upper(c))
    return ("P", c.ref("type"), tuple(path_projected_ids(ws, c)), lower(c), upper(c))


def entity_identity(ws: Workspace, entity: Element) -> tuple:
    """Entity::getEntityIdentity (bag semantics -> sorted tuple)."""
    contrib = sorted((repr(identity_contribution(ws, c)) for c in all_chars(ws, entity)))
    basis = sorted(get_basis_entities(ws, entity))
    return (tuple(contrib), tuple(basis))


# --- Measurement ---------------------------------------------------------------------------

def axis_vtus(ws: Workspace, axis: Element) -> list[str]:
    """MeasurementAxis::getValueTypeUnits."""
    if axis.refs("valueTypeUnit"):
        return axis.refs("valueTypeUnit")
    msa = ws.get(axis.ref("measurementSystemAxis"))
    return msa.refs("defaultValueTypeUnit") if msa is not None else []


def is_standard_measurement(ws: Workspace, meas: Element) -> bool:
    ms = ws.get(meas.ref("measurementSystem"))
    return ms is not None and ms.type == "logical.StandardMeasurementSystem"


def vt_of_vtu(ws: Workspace, vtu_id: str) -> Element | None:
    vtu = ws.get(vtu_id)
    return ws.get(vtu.ref("valueType")) if vtu is not None else None


def bag(items) -> list:
    return sorted((x if x is not None else "") for x in items)
