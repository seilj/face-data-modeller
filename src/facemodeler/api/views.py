"""Read-side helpers that turn model elements into JSON for the UI."""
from __future__ import annotations

from ..metamodel import metamodel
from ..model import Element
from ..model.workspace import Workspace
from ..rules.helpers import all_chars, get_rolename, get_type, local_chars
from ..scaffold.realize import is_deprecated


def short(ws: Workspace, el: Element | None) -> dict | None:
    if el is None:
        return None
    return {"id": el.id, "name": el.label(), "type": el.type, "metatype": el.meta.name, "level": el.meta.level,
            "sdm": ws.is_sdm(el), "deprecated": is_deprecated(el) if el.meta.is_element else False}


def tree_node(ws: Workspace, el: Element, depth: int = 99) -> dict:
    kids = [c for c in el.children()]
    node = {"id": el.id, "type": el.type, "metatype": el.meta.name, "label": el.label(), "feature": el.feature,
            "level": el.meta.level, "isPackage": el.type.startswith("datamodel."),
            "raw": len(el.raws())}
    if "realizes" in el.meta.features and not el.meta.features["realizes"].many and el.ref("realizes"):
        node["realizes"] = el.ref("realizes")
    if depth > 0:
        node["children"] = [tree_node(ws, c, depth - 1) for c in kids]
    else:
        node["childCount"] = len(kids)
    return node


def element_detail(ws: Workspace, el: Element, problems: list[dict]) -> dict:
    mc = el.meta
    attrs = {}
    refs = {}
    for fname, f in mc.features.items():
        if f.is_primitive:
            attrs[fname] = el.attrs.get(fname, el.get(fname))
        elif f.is_reference:
            refs[fname] = [short(ws, ws.get(t)) or {"id": t, "name": t, "missing": True} for t in el.refs(fname)]
    children = {}
    for fname, f in mc.features.items():
        if f.is_containment:
            children[fname] = [child_summary(ws, c) for c in el.children(fname)]
    backrefs = {}
    for r in ws.referrers(el.id):
        for fname, f in r.meta.features.items():
            if f.is_reference and el.id in r.refs(fname):
                backrefs.setdefault(fname, []).append(short(ws, r))
    extra = {k: v for k, v in el.attrs.items() if k not in mc.features}
    d = {"id": el.id, "type": el.type, "metatype": mc.name, "level": mc.level, "readonly": el.readonly,
         "sdm": ws.is_sdm(el), "label": el.label(), "path": el.path_label(),
         "parent": short(ws, el.parent) if el.parent is not None else None, "feature": el.feature,
         "attrs": attrs, "refs": refs, "children": children, "backrefs": backrefs, "extraAttrs": extra,
         "raw": [{"tag": r.et.tag, "xmiType": r.et.get("{http://www.omg.org/XMI}type")} for r in el.raws()],
         "problems": [p for p in problems if p["element"] == el.id]}
    if el.type.endswith(".Entity") or el.type.endswith(".Association"):
        d["allCharacteristics"] = [child_summary(ws, c) | {"inherited": c.parent is not el} for c in all_chars(ws, el)]
    return d


def child_summary(ws: Workspace, c: Element) -> dict:
    d = {"id": c.id, "type": c.type, "metatype": c.meta.name, "label": c.label()}
    for k in ("rolename", "lowerBound", "upperBound", "sourceLowerBound", "sourceUpperBound", "precision",
              "constraintText", "value"):
        if k in c.meta.features:
            d[k] = c.attrs.get(k, c.get(k))
    for k in ("type", "realizes", "specializes"):
        if k in c.meta.features and c.meta.features[k].is_reference:
            d[k + "Ref"] = short(ws, ws.get(c.ref(k)))
    if c.type.endswith(".Participant"):
        d["rolenameEffective"] = get_rolename(ws, c)
        rt = get_type(ws, c)
        d["resolvedType"] = short(ws, rt)
        path = []
        pn = c.child("path")
        while pn is not None:
            pc = ws.get(pn.ref("projectedCharacteristic") or pn.ref("projectedParticipant"))
            path.append({"id": pn.id, "kind": pn.meta.name, "projected": short(ws, pc)})
            pn = pn.child("node")
        d["path"] = path
    return d


def candidates(ws: Workspace, feature: str, el: Element | None = None, type_key: str | None = None,
               parent: Element | None = None, q: str = "", limit: int = 300,
               realizes: Element | None = None) -> list[dict]:
    """Valid targets for a reference feature – the UI only offers these ("impossible states are
    not selectable"). ``realizes`` stands in for the realized Characteristic of an element that is
    about to be created (type of a new logical/platform Characteristic)."""
    mm = metamodel()
    tkey = el.type if el is not None else type_key
    mc = mm.get(tkey)
    f = mc.features[feature]
    owner = el.parent if el is not None else parent
    pool: list[Element] = ws.of_kind(f.type)
    lvl = mc.level

    def entities(level: str, assoc: bool | None = None):
        out = ws.of_kind(f"{level}.Entity")
        if assoc is not None:
            out = [e for e in out if e.type.endswith(".Association") == assoc]
        return out

    realized_of_owner = ws.get(owner.ref("realizes")) if owner is not None and "realizes" in owner.meta.features else None
    if feature == "realizes":
        if tkey in ("logical.Entity", "platform.Entity", "logical.Association", "platform.Association"):
            up = "conceptual" if lvl == "logical" else "logical"
            pool = entities(up, tkey.endswith("Association"))
        elif tkey.endswith(".Composition") and lvl in ("logical", "platform"):
            pool = realized_of_owner.children("composition") if realized_of_owner is not None else []
        elif tkey.endswith(".Participant") and lvl in ("logical", "platform"):
            pool = realized_of_owner.children("participant") if realized_of_owner is not None else []
    elif feature == "type" and tkey in ("logical.Participant", "platform.Participant"):
        rz = ws.get(el.ref("realizes")) if el is not None else realizes
        rt = ws.get(rz.ref("type")) if rz is not None else None
        if rt is not None:
            pool = [e for e in ws.realized_by(rt.id) if e.is_kind(f"{lvl}.Entity")]
    elif feature == "type" and tkey == "logical.Composition":
        rz = ws.get(el.ref("realizes")) if el is not None else realizes
        rt = ws.get(rz.ref("type")) if rz is not None else None
        if rt is not None and rt.type == "conceptual.Observable":
            pool = [m for m in ws.realized_by(rt.id) if m.type == "logical.Measurement"]
        elif rt is not None:
            pool = [e for e in ws.realized_by(rt.id) if e.is_kind("logical.Entity")]
    elif feature == "type" and tkey == "platform.Composition":
        rz = ws.get(el.ref("realizes")) if el is not None else realizes
        rt = ws.get(rz.ref("type")) if rz is not None else None
        if rt is not None and rt.type == "logical.Measurement":
            pool = [p for p in ws.realized_by(rt.id) if p.is_kind("platform.PlatformDataType")]
        elif rt is not None:
            pool = [e for e in ws.realized_by(rt.id) if e.is_kind("platform.Entity")]
    elif feature == "specializes" and tkey.endswith((".Entity", ".Association")):
        pool = [e for e in entities(lvl) if el is None or e.id != el.id]
    elif feature == "specializes" and el is not None and el.parent is not None:
        sup = ws.get(el.parent.ref("specializes"))
        pool = []
        seen = set()
        while sup is not None and sup.id not in seen:
            seen.add(sup.id)
            pool.extend(local_chars(sup))
            sup = ws.get(sup.ref("specializes"))
    qq = (q or "").lower().strip()
    out = []
    for e in pool:
        if not mm.is_kind_of(e.type, f.type):
            continue
        lab = e.label()
        ll = lab.lower()
        if qq:
            if ll == qq:
                rank = 0
            elif ll.startswith(qq):
                rank = 1
            elif qq in ll:
                rank = 2
            elif qq in (e.description or "").lower():
                rank = 3
            else:
                continue
        else:
            rank = 0
        dep = is_deprecated(e) if e.meta.is_element else False
        out.append({"id": e.id, "name": lab, "type": e.type, "metatype": e.meta.name, "sdm": ws.is_sdm(e),
                    "deprecated": dep, "description": (e.description or "")[:180],
                    "owner": e.parent.label() if e.parent is not None and not e.meta.is_element else None,
                    "_rank": (rank, dep, len(lab), ll)})
    out.sort(key=lambda d: d["_rank"])
    for d in out:
        d.pop("_rank")
    return out[:limit]


def diagram(ws: Workspace, level: str, layout: dict) -> dict:
    nodes, edges = [], []
    ents = [e for e in ws.of_kind(f"{level}.Entity", include_sdm=False)]
    ids = {e.id for e in ents}
    for e in ents:
        chars = []
        for c in local_chars(e):
            t = get_type(ws, c)
            chars.append({"id": c.id, "rolename": get_rolename(ws, c) or "", "kind": c.meta.name,
                          "type": t.label() if t else "?", "typeId": t.id if t else None,
                          "mult": f"{c.get_int('lowerBound', 1)}..{'*' if c.get_int('upperBound', 1) == -1 else c.get_int('upperBound', 1)}"})
            if t is not None and t.id in ids:
                part = c.type.endswith("Participant")
                edge = {"id": c.id, "from": e.id, "to": t.id, "kind": "participant" if part else "composition",
                        "label": get_rolename(ws, c) or "", "mult": chars[-1]["mult"]}
                if part:
                    su = c.get_int("sourceUpperBound", -1)
                    edge["source"] = f"{c.get_int('sourceLowerBound', 0)}..{'*' if su == -1 else su}"
                edges.append(edge)
        sp = e.ref("specializes")
        if sp in ids:
            edges.append({"id": e.id + ":spec", "from": e.id, "to": sp, "kind": "specializes", "label": ""})
        pos = (layout or {}).get(e.id)
        nodes.append({"id": e.id, "name": e.name, "type": e.type, "assoc": e.type.endswith("Association"),
                      "chars": chars, "x": pos.get("x") if pos else None, "y": pos.get("y") if pos else None,
                      "realizes": short(ws, ws.get(e.ref("realizes"))) if "realizes" in e.meta.features else None,
                      "basis": [ws.get(b).name for b in e.refs("basisEntity") if ws.get(b)]})
    return {"level": level, "nodes": nodes, "edges": edges}


# ------------------------------------------------------------------------------------------------
# diagram connections: what dragging one Entity onto another can create
# ------------------------------------------------------------------------------------------------

def _specializes_closure(ws: Workspace, el: Element) -> set[str]:
    out, cur = set(), el
    while cur is not None and cur.id not in out:
        out.add(cur.id)
        cur = ws.get(cur.ref("specializes"))
    return out


def connect_options(ws: Workspace, src: Element, tgt: Element) -> list[dict]:
    """CDM: Composition, Participant, new Association, specializes.
    LDM/PDM: realize a not-yet-realized Characteristic of the realized Entity whose type is realized by the
    target (UDDL typeConsistentWithRealization), or specializes when it mirrors the realized specialization."""
    lvl = src.meta.level
    if ws.is_sdm(src) or not src.is_kind(f"{lvl}.Entity") or not tgt.is_kind(f"{lvl}.Entity"):
        return []
    s_assoc, t_assoc = src.type.endswith("Association"), tgt.type.endswith("Association")
    out: list[dict] = []
    if lvl == "conceptual":
        out.append({"action": "composition", "owner": src.id, "type": tgt.id})
        if src.id != tgt.id:
            if s_assoc:
                out.append({"action": "participant", "owner": src.id, "type": tgt.id})
            if t_assoc and not ws.is_sdm(tgt):
                out.append({"action": "participant", "owner": tgt.id, "type": src.id})
            out.append({"action": "association", "types": [src.id, tgt.id]})
            # Entity specializes Entity, Association specializes Association (no cycles)
            if s_assoc == t_assoc and src.ref("specializes") != tgt.id and src.id not in _specializes_closure(ws, tgt):
                out.append({"action": "specializes", "owner": src.id, "type": tgt.id})
        return out
    up_s, up_t = ws.get(src.ref("realizes")), ws.get(tgt.ref("realizes"))
    if up_s is None or up_t is None:
        return out

    def realize_opts(owner: Element, upper: Element, typ: Element, want_type: str):
        done = {c.ref("realizes") for c in local_chars(owner)}
        for uc in local_chars(upper):
            if uc.ref("type") == want_type and uc.id not in done:
                out.append({"action": "realize", "owner": owner.id, "realizes": uc.id, "type": typ.id,
                            "rolename": uc.attrs.get("rolename", ""), "kind": uc.meta.name})
    realize_opts(src, up_s, tgt, up_t.id)
    if t_assoc and src.id != tgt.id and not ws.is_sdm(tgt):
        done = {c.ref("realizes") for c in local_chars(tgt)}
        for uc in up_t.children("participant"):
            if uc.ref("type") == up_s.id and uc.id not in done:
                out.append({"action": "realize", "owner": tgt.id, "realizes": uc.id, "type": src.id,
                            "rolename": uc.attrs.get("rolename", ""), "kind": uc.meta.name})
    if src.id != tgt.id and s_assoc == t_assoc and up_s.ref("specializes") == up_t.id and src.ref("specializes") != tgt.id:
        out.append({"action": "specializes", "owner": src.id, "type": tgt.id})
    return out


# ------------------------------------------------------------------------------------------------
# candidate tree: the same candidates, placed in their package hierarchy (user model and SDM)
# ------------------------------------------------------------------------------------------------

_ROOT_TYPES = ("datamodel.DataModel", "face.ArchitectureModel")


def candidate_tree(ws: Workspace, items: list[dict], user_label: str, sdm_label: str) -> dict:
    """Nest candidates under their ancestor packages, keeping the SDM's own structure.
    Chains of packages that only hold one sub-package are shown as one node ("A / B")."""
    roots = {"user": {"id": "#user", "name": user_label, "kind": "root", "children": [], "count": 0},
             "sdm": {"id": "#sdm", "name": sdm_label, "kind": "root", "children": [], "count": 0}}
    nodes: dict[str, dict] = {}
    for it in items:
        el = ws.get(it["id"])
        if el is None:
            continue
        chain = []
        p = el.parent
        while p is not None and p.type not in _ROOT_TYPES:
            chain.append(p)
            p = p.parent
        root = roots["sdm" if it.get("sdm") else "user"]
        root["count"] += 1
        cur = root
        for anc in reversed(chain):
            node = nodes.get(anc.id)
            if node is None:
                node = {"id": anc.id, "name": anc.label(),
                        "kind": "package" if anc.type.startswith("datamodel.") else "group",
                        "level": anc.meta.level, "children": [], "count": 0}
                nodes[anc.id] = node
                cur["children"].append(node)
            node["count"] += 1
            cur = node
        cur["children"].append({**it, "kind": "item"})

    def tidy(node: dict) -> dict:
        kids = [tidy(k) if k["kind"] != "item" else k for k in node["children"]]
        groups = sorted((k for k in kids if k["kind"] != "item"),
                        key=lambda k: (k["name"].lower().startswith("deprecated"), k["name"].lower()))
        leaves = sorted((k for k in kids if k["kind"] == "item"),
                        key=lambda k: (bool(k.get("deprecated")), k["name"].lower()))
        node["children"] = groups + leaves
        # path compression: package holding exactly one package and nothing else
        while (node["kind"] == "package" and len(node["children"]) == 1
               and node["children"][0]["kind"] == "package"):
            only = node["children"][0]
            node = {**only, "name": f"{node['name']} / {only['name']}"}
        return node

    out = [tidy(r) for r in (roots["user"], roots["sdm"]) if r["count"]]
    return {"roots": out, "total": sum(r["count"] for r in out)}
