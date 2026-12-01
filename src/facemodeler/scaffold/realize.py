"""C→L→P scaffolding.  Every function *plans* a list of commands (see store.commands); nothing is
applied here, so the UI can preview and the same path is used by AI proposals and undo/redo.

Platform type selection follows FACE RIG Vol.3 §3.2.4.1 Table 4 / UDDL §8.5:
  * ValueTypeUnit → Primitive
  * Measurement with 1 axis, 1 VTU, no attributes → Primitive
  * Measurement with 1 axis, n VTUs, no attributes → Struct, one member per VTU
  * Measurement with n axes → Struct, one member per MeasurementAxis
  * Measurement with attributes → Struct with an extra member per MeasurementAttribute
  * MeasurementAxis with 1 VTU → Primitive; with n VTUs → Struct (one member per VTU)
  * Measurement on a StandardMeasurementSystem → Sequence (of octets)
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..model import Element
from ..model.workspace import Workspace
from ..rules.helpers import axis_vtus, is_standard_measurement, local_chars
from ..sdm.library import tokens

PRIM_BY_VT = {
    "logical.Boolean": "platform.Boolean", "logical.Character": "platform.Char", "logical.String": "platform.String",
    "logical.Integer": "platform.Long", "logical.Natural": "platform.ULong", "logical.Real": "platform.Double",
    "logical.NonNegativeReal": "platform.Double", "logical.Enumerated": "platform.Enumeration",
}
_SUFFIXES = ("_MeasSysAxis", "_MeasAxis", "_Meas", "MeasurementAxis", "Measurement", "ValueTypeUnit", "_VTU")


def is_deprecated(el: Element) -> bool:
    return el.description.lstrip().upper().startswith("[DEPRECATED]") or el.name.endswith("_deprecated")


def lower_camel(name: str) -> str:
    for s in _SUFFIXES:
        if name.endswith(s) and len(name) > len(s):
            name = name[: -len(s)]
            break
    parts = [p for p in re.split(r"[_\W]+", name) if p]
    if not parts:
        return "value"
    s = parts[0][:1].lower() + parts[0][1:] + "".join(p[:1].upper() + p[1:] for p in parts[1:])
    if not re.match(r"[a-zA-Z]", s):
        s = "v" + s
    return s


# ---------------------------------------------------------------------------------------------
# Candidates
# ---------------------------------------------------------------------------------------------

def describe_measurement(ws: Workspace, m: Element) -> dict:
    ms = ws.get(m.ref("measurementSystem"))
    axes = []
    for a in m.refs("measurementAxis"):
        ax = ws.get(a)
        if ax is None:
            continue
        vt = []
        for v in axis_vtus(ws, ax):
            vtu = ws.get(v)
            if vtu is None:
                continue
            unit = ws.get(vtu.ref("unit"))
            vtype = ws.get(vtu.ref("valueType"))
            vt.append({"id": vtu.id, "name": vtu.name, "unit": unit.name if unit else None,
                       "valueType": vtype.name if vtype else None})
        axes.append({"id": ax.id, "name": ax.name, "vtus": vt})
    n_vtu = sum(len(a["vtus"]) for a in axes)
    std = is_standard_measurement(ws, m)
    shape = "sequence" if std else ("primitive" if n_vtu == 1 and not m.children("attribute") else "struct")
    return {"id": m.id, "name": m.name, "description": m.description, "sdm": ws.is_sdm(m),
            "deprecated": is_deprecated(m), "measurementSystem": ms.name if ms else None,
            "standard": std, "axes": axes, "attributes": [a.attrs.get("rolename") for a in m.children("attribute")],
            "platformShape": shape}


def measurement_candidates(ws: Workspace, observable_id: str, hint: str = "") -> list[dict]:
    cands = [m for m in ws.realized_by(observable_id) if m.type == "logical.Measurement"]
    ht = set(tokens(hint))
    used = {c.ref("type") for c in ws.user.elements() if c.type == "logical.Composition"}

    def score(m: Element):
        mt = set(tokens(m.name))
        return (is_deprecated(m), m.id not in used, -len(ht & mt), len(m.name), m.name)
    return [describe_measurement(ws, m) for m in sorted(cands, key=score)]


def default_measurement(ws: Workspace, observable_id: str, hint: str = "") -> str | None:
    c = measurement_candidates(ws, observable_id, hint)
    return c[0]["id"] if c else None


# ---------------------------------------------------------------------------------------------
# Planner
# ---------------------------------------------------------------------------------------------

@dataclass
class Plan:
    commands: list[dict] = field(default_factory=list)
    warnings: list[dict] = field(default_factory=list)
    created: dict[str, str] = field(default_factory=dict)  # source id -> temp id of the realization

    def to_dict(self) -> dict:
        return {"commands": self.commands, "warnings": self.warnings, "created": self.created}


class Planner:
    def __init__(self, ws: Workspace, packages: dict[str, str], settings: dict | None = None,
                 notes: dict | None = None):
        self.ws = ws
        self.pk = packages  # level -> package id
        self.settings = settings or {}
        self.down = (notes or {}).get("downselect", {})
        self.plan = Plan()
        self._n = 0
        self._names: dict[str, set[str]] = {"conceptual": set(), "logical": set(), "platform": set()}
        self._realizing: dict[str, str] = {}  # target id -> (temp) id of planned realization

    # --- utilities -------------------------------------------------------------------------
    def tmp(self) -> str:
        self._n += 1
        return f"$s{self._n}"

    def unique_name(self, level: str, base: str) -> str:
        base = re.sub(r"[^_a-zA-Z0-9]", "_", base) or "Element"
        if not re.match(r"[a-zA-Z]", base):
            base = "E_" + base
        existing = {e.name.lower() for e in self.ws.of_kind(f"{level}.Element")} | self._names[level]
        name, i = base, 2
        while name.lower() in existing:
            name = f"{base}_{i}"
            i += 1
        self._names[level].add(name.lower())
        return name

    def create(self, type_: str, parent: str, feature: str, attrs: dict, refs: dict | None = None) -> str:
        t = self.tmp()
        self.plan.commands.append({"op": "create", "type": type_, "parent": parent, "feature": feature, "id": t,
                                   "attrs": attrs, "refs": refs or {}})
        return t

    def warn(self, ko: str, en: str, el: str | None = None):
        self.plan.warnings.append({"ko": ko, "en": en, "element": el})

    def _existing_realization(self, target_id: str, kind: str) -> str | None:
        if target_id in self._realizing:
            return self._realizing[target_id]
        for e in self.ws.realized_by(target_id):
            if e.is_kind(kind) and not self.ws.is_sdm(e):
                return e.id
        return None

    def _precision_for(self, pdt_type: str) -> str | None:
        from ..metamodel import metamodel
        mm = metamodel()
        if not mm.is_kind_of(pdt_type, "platform.Number"):
            return None
        if mm.is_kind_of(pdt_type, "platform.Integer"):
            return str(self.settings.get("precision.integer", 1))
        return str(self.settings.get("precision.real", 0.001))

    # --- logical ---------------------------------------------------------------------------
    def logical_entity(self, c_entity: Element, choices: dict | None = None, recursive: bool = True,
                       empty: bool = False) -> str | None:
        """Plan (or complete) a logical Entity realizing ``c_entity``. Returns its (temp) id.
        ``empty`` creates only the Entity; characteristics are then added one by one."""
        choices = choices or {}
        ws = self.ws
        if c_entity.id in self._realizing:
            return self._realizing[c_entity.id]
        existing = self._existing_realization(c_entity.id, "logical.Entity")
        assoc = c_entity.type == "conceptual.Association"
        if existing is None:
            ltype = "logical.Association" if assoc else "logical.Entity"
            refs = {"realizes": [c_entity.id]}
            sup = ws.get(c_entity.ref("specializes"))
            if sup is not None:
                lsup = self._existing_realization(sup.id, "logical.Entity")
                if lsup is None and recursive:
                    lsup = self.logical_entity(sup, choices, recursive)
                if lsup:
                    refs["specializes"] = [lsup]
            lid = self.create(ltype, self.pk["logical"], "element",
                              {"name": self.unique_name("logical", c_entity.name), "description": c_entity.description},
                              refs)
            self._realizing[c_entity.id] = lid
            self.plan.created[c_entity.id] = lid
            done: set[str] = set()
        else:
            lid = existing
            self._realizing[c_entity.id] = lid
            le = ws.get(lid)
            done = {c.ref("realizes") for c in local_chars(le)} if le is not None else set()
        if empty:
            return lid
        for comp in c_entity.children("composition"):
            if comp.id in done or self.down.get(comp.id) or choices.get(comp.id) == "skip":
                continue
            ct = ws.get(comp.ref("type"))
            if ct is None:
                continue
            attrs = {"rolename": comp.attrs.get("rolename", ""), "lowerBound": str(comp.get_int("lowerBound", 1)),
                     "upperBound": str(comp.get_int("upperBound", 1))}
            if comp.attrs.get("description"):
                attrs["description"] = comp.attrs["description"]
            if ct.type == "conceptual.Observable":
                mid = choices.get(comp.id) or default_measurement(ws, ct.id, comp.attrs.get("rolename", ""))
                if not mid:
                    self.warn(f"'{comp.label()}'({ct.name})을 realize할 Measurement가 SDM에 없습니다. "
                              "'새 Measurement'로 만든 뒤 다시 시도하세요.",
                              f"No Measurement realizes Observable {ct.name}.", comp.id)
                    continue
                self.create("logical.Composition", lid, "composition", attrs,
                            {"type": [mid], "realizes": [comp.id]})
            else:
                lt = choices.get(comp.id) or self._existing_realization(ct.id, "logical.Entity")
                if lt is None and recursive:
                    lt = self.logical_entity(ct, {}, recursive)
                if lt is None:
                    self.warn(f"'{comp.label()}'의 type Entity '{ct.name}'의 LDM realization이 없습니다.",
                              f"Entity {ct.name} has no logical realization.", comp.id)
                    continue
                self.create("logical.Composition", lid, "composition", attrs, {"type": [lt], "realizes": [comp.id]})
        if assoc:
            for p in c_entity.children("participant"):
                if p.id in done or self.down.get(p.id):
                    continue
                self._participant(p, lid, "logical", recursive)
        return lid

    def _participant(self, p: Element, owner: str, level: str, recursive: bool):
        ws = self.ws
        pt = ws.get(p.ref("type"))
        if pt is None:
            return
        kind = f"{level}.Entity"
        tid = self._existing_realization(pt.id, kind)
        if tid is None and recursive:
            tid = self.logical_entity(pt, {}, recursive) if level == "logical" else self.platform_entity(pt, {}, recursive)
        if tid is None:
            self.warn(f"Participant '{p.label()}'의 type '{pt.name}'에 {level} realization이 없습니다.",
                      f"No {level} realization for {pt.name}.", p.id)
            return
        if p.child("path") is not None:
            self.warn(f"Participant '{p.label()}'에 path가 있어 자동 생성하지 않았습니다. path 편집기로 직접 지정하세요.",
                      f"Participant {p.label()} has a path; create it manually.", p.id)
            return
        attrs = {"rolename": p.attrs.get("rolename", ""), "lowerBound": str(p.get_int("lowerBound", 1)),
                 "upperBound": str(p.get_int("upperBound", 1)),
                 "sourceLowerBound": str(p.get_int("sourceLowerBound", 0)),
                 "sourceUpperBound": str(p.get_int("sourceUpperBound", -1))}
        self.create(f"{level}.Participant", owner, "participant", attrs, {"type": [tid], "realizes": [p.id]})

    # --- platform --------------------------------------------------------------------------
    def platform_entity(self, l_entity: Element, choices: dict | None = None, recursive: bool = True,
                        empty: bool = False) -> str | None:
        choices = choices or {}
        ws = self.ws
        if l_entity.id in self._realizing:
            return self._realizing[l_entity.id]
        existing = self._existing_realization(l_entity.id, "platform.Entity")
        assoc = l_entity.type == "logical.Association"
        if existing is None:
            refs = {"realizes": [l_entity.id]}
            sup = ws.get(l_entity.ref("specializes"))
            if sup is not None:
                psup = self._existing_realization(sup.id, "platform.Entity")
                if psup is None and recursive:
                    psup = self.platform_entity(sup, choices, recursive)
                if psup:
                    refs["specializes"] = [psup]
            pid = self.create("platform.Association" if assoc else "platform.Entity", self.pk["platform"], "element",
                              {"name": self.unique_name("platform", l_entity.name),
                               "description": l_entity.description}, refs)
            self._realizing[l_entity.id] = pid
            self.plan.created[l_entity.id] = pid
            done: set[str] = set()
        else:
            pid = existing
            self._realizing[l_entity.id] = pid
            pe = ws.get(pid)
            done = {c.ref("realizes") for c in local_chars(pe)} if pe is not None else set()
        if empty:
            return pid
        for comp in l_entity.children("composition"):
            if comp.id in done or self.down.get(comp.id) or choices.get(comp.id) == "skip":
                continue
            ct = ws.get(comp.ref("type"))
            if ct is None:
                continue
            attrs = {"rolename": comp.attrs.get("rolename", ""), "lowerBound": str(comp.get_int("lowerBound", 1)),
                     "upperBound": str(comp.get_int("upperBound", 1))}
            if ct.type == "logical.Measurement":
                tid = choices.get(comp.id) or self.platform_type(ct)
                ttype = self._type_of(tid)
                prec = (choices.get(comp.id + ":precision") if isinstance(choices.get(comp.id + ":precision"), str)
                        else None) or (self._precision_for(ttype) if ttype else None)
                if prec:
                    attrs["precision"] = prec
                self.create("platform.Composition", pid, "composition", attrs, {"type": [tid], "realizes": [comp.id]})
            else:
                tid = choices.get(comp.id) or self._existing_realization(ct.id, "platform.Entity")
                if tid is None and recursive:
                    tid = self.platform_entity(ct, {}, recursive)
                if tid is None:
                    continue
                self.create("platform.Composition", pid, "composition", attrs, {"type": [tid], "realizes": [comp.id]})
        if assoc:
            for p in l_entity.children("participant"):
                if p.id in done or self.down.get(p.id):
                    continue
                self._participant(p, pid, "platform", recursive)
        return pid

    def _type_of(self, id_: str) -> str | None:
        el = self.ws.get(id_)
        if el is not None:
            return el.type
        for c in self.plan.commands:
            if c.get("id") == id_:
                return c["type"]
        return None

    def _prim_for_vtu(self, vtu: Element) -> str:
        vt = self.ws.get(vtu.ref("valueType"))
        kind = PRIM_BY_VT.get(vt.type if vt else "", "platform.Double")
        c = vtu.child("constraint")
        if kind == "platform.String" and c is not None and c.type == "logical.FixedLengthStringConstraint":
            return "platform.CharArray"
        return kind

    def _prim_attrs(self, kind: str, vtu: Element | None) -> dict:
        if kind == "platform.CharArray" and vtu is not None:
            c = vtu.child("constraint")
            return {"length": str(c.get_int("length", 1) if c is not None else 1)}
        return {}

    def vtu_primitive(self, vtu: Element, realizes: Element | None = None) -> str:
        target = realizes or vtu
        got = self._existing_realization(target.id, "platform.Primitive")
        if got:
            return got
        kind = self._prim_for_vtu(vtu)
        name = self.unique_name("platform", f"{target.name}_{kind.split('.')[-1]}")
        attrs = {"name": name, "description": f"Platform realization of {target.name}"}
        attrs.update(self._prim_attrs(kind, vtu))
        tid = self.create(kind, self.pk["platform"], "element", attrs, {"realizes": [target.id]})
        self._realizing[target.id] = tid
        return tid

    def axis_type(self, axis: Element) -> str:
        got = self._existing_realization(axis.id, "platform.PlatformDataType")
        if got:
            return got
        vtus = [self.ws.get(v) for v in axis_vtus(self.ws, axis)]
        vtus = [v for v in vtus if v is not None]
        if len(vtus) == 1:
            return self.vtu_primitive(vtus[0], realizes=axis)
        sid = self.create("platform.Struct", self.pk["platform"], "element",
                          {"name": self.unique_name("platform", f"{axis.name}_Struct"),
                           "description": f"Platform realization of {axis.name}"}, {"realizes": [axis.id]})
        self._realizing[axis.id] = sid
        self._members(sid, [(v, self.vtu_primitive(v)) for v in vtus])
        return sid

    def _members(self, struct_id: str, items: list[tuple[Element, str]], realizes: list[str | None] | None = None):
        used: set[str] = set()
        for i, (src, tid) in enumerate(items):
            rn = lower_camel(src.name if src.meta.is_element else (src.attrs.get("rolename") or "member"))
            base, n = rn, 2
            while rn in used:
                rn = f"{base}{n}"
                n += 1
            used.add(rn)
            attrs = {"rolename": rn}
            prec = self._precision_for(self._type_of(tid) or "")
            if prec:
                attrs["precision"] = prec
            refs = {"type": [tid]}
            if realizes and realizes[i]:
                refs["realizes"] = [realizes[i]]
            self.plan.commands.append({"op": "create", "type": "platform.StructMember", "parent": struct_id,
                                       "feature": "member", "id": self.tmp(), "attrs": attrs, "refs": refs})

    def platform_type(self, meas: Element) -> str:
        """Plan the PlatformDataType realizing a Measurement (reused if one exists)."""
        ws = self.ws
        got = self._existing_realization(meas.id, "platform.PlatformDataType")
        if got:
            return got
        if is_standard_measurement(ws, meas):
            tid = self.create("platform.Sequence", self.pk["platform"], "element",
                              {"name": self.unique_name("platform", f"{meas.name}_Seq"),
                               "description": f"Platform realization of {meas.name}"}, {"realizes": [meas.id]})
            self._realizing[meas.id] = tid
            return tid
        axes = [a for a in (ws.get(x) for x in meas.refs("measurementAxis")) if a is not None]
        attrs = meas.children("attribute")
        all_vtus = [ws.get(v) for a in axes for v in axis_vtus(ws, a)]
        all_vtus = [v for v in all_vtus if v is not None]
        if len(all_vtus) == 1 and not attrs:
            return self.vtu_primitive(all_vtus[0], realizes=meas)
        sid = self.create("platform.Struct", self.pk["platform"], "element",
                          {"name": self.unique_name("platform", f"{meas.name}_Struct"),
                           "description": f"Platform realization of {meas.name}"}, {"realizes": [meas.id]})
        self._realizing[meas.id] = sid
        if len(axes) == 1 and not attrs:
            self._members(sid, [(v, self.vtu_primitive(v)) for v in all_vtus])
        else:
            items = [(a, self.axis_type(a)) for a in axes]
            reals: list[str | None] = [None] * len(items)
            for at in attrs:
                am = ws.get(at.ref("type"))
                if am is None:
                    continue
                items.append((at, self.platform_type(am)))
                reals.append(at.id)
            self._members(sid, items, reals)
        return sid

    # --- one characteristic at a time ---------------------------------------------------------
    def auto_type(self, level: str, realized_type: Element | None, hint: str = "") -> str | None:
        """Type for a ``level`` Characteristic whose realized Characteristic has ``realized_type``.
        Logical: an Observable gets its default Measurement, an Entity its logical realization.
        Platform: a Measurement gets its Table 4 PlatformDataType, an Entity its platform realization."""
        if realized_type is None:
            return None
        if level == "logical":
            if realized_type.type == "conceptual.Observable":
                return default_measurement(self.ws, realized_type.id, hint)
            return (self._existing_realization(realized_type.id, "logical.Entity")
                    or self.logical_entity(realized_type, {}, True))
        if realized_type.type == "logical.Measurement":
            return self.platform_type(realized_type)
        if realized_type.is_kind("logical.Entity"):
            return (self._existing_realization(realized_type.id, "platform.Entity")
                    or self.platform_entity(realized_type, {}, True))
        return None

    def characteristic(self, owner: Element, realizes: Element, type_id: str | None = None,
                       rolename: str | None = None, lower: int | None = None, upper: int | None = None,
                       precision: str | None = None, description: str | None = None) -> str | None:
        """Plan one logical/platform Characteristic of ``owner`` that realizes ``realizes``
        (UDDL 5.4: realizes is mandatory below the conceptual level). ``type_id`` None = automatic."""
        level = owner.meta.level
        part = realizes.meta.name == "Participant"
        rn = rolename if rolename is not None else realizes.attrs.get("rolename", "")
        if type_id is None:
            type_id = self.auto_type(level, self.ws.get(realizes.ref("type")), rn)
            if type_id is None:
                rt = self.ws.get(realizes.ref("type"))
                self.warn(f"'{realizes.label()}'의 type '{rt.name if rt else '?'}'을(를) realize하는 "
                          f"{level} 요소가 없습니다. type을 직접 고르거나 새로 만드세요.",
                          f"Nothing realizes the type of {realizes.label()} at {level} level.", realizes.id)
                return None
        attrs = {"rolename": rn,
                 "lowerBound": str(lower if lower is not None else realizes.get_int("lowerBound", 1)),
                 "upperBound": str(upper if upper is not None else realizes.get_int("upperBound", 1))}
        if part:
            attrs["sourceLowerBound"] = str(realizes.get_int("sourceLowerBound", 0))
            attrs["sourceUpperBound"] = str(realizes.get_int("sourceUpperBound", -1))
        elif level == "platform":
            prec = precision or self._precision_for(self._type_of(type_id) or "")
            if prec:
                attrs["precision"] = str(prec)
        if description:
            attrs["description"] = description
        return self.create(f"{level}.{'Participant' if part else 'Composition'}", owner.id,
                           "participant" if part else "composition", attrs,
                           {"type": [type_id], "realizes": [realizes.id]})

    def retype(self, char: Element, type_id: str, regenerate: bool = True):
        """Change a Characteristic's type. With ``regenerate`` the Characteristics that realize it are
        re-typed to stay consistent (typeConsistentWithRealization), keeping their rolenames."""
        cmd = {"op": "update", "id": char.id, "refs": {"type": [type_id]}}
        if char.meta.level == "platform" and char.meta.name == "Composition":
            prec = self._precision_for(self._type_of(type_id) or "")
            if prec and not char.attrs.get("precision"):
                cmd["attrs"] = {"precision": prec}
            elif not prec and char.attrs.get("precision"):
                cmd["attrs"] = {"precision": None}
        self.plan.commands.append(cmd)
        if not regenerate:
            return
        new_t = self.ws.get(type_id)
        for low in self.ws.realized_by(char.id):
            if self.ws.is_sdm(low) or low.meta.name not in ("Composition", "Participant"):
                continue
            if new_t is None:
                self.warn(f"'{low.label()}'은(는) 새로 만들어지는 type을 따라 직접 다시 지정해야 합니다.",
                          f"Re-type {low.label()} manually.", low.id)
                continue
            tid = self.auto_type(low.meta.level, new_t, low.attrs.get("rolename", ""))
            if tid is None:
                self.warn(f"'{low.label()}': 새 type '{new_t.name}'을(를) realize하는 {low.meta.level} 요소가 "
                          "없어 그대로 두었습니다.", f"{low.label()}: nothing realizes {new_t.name}.", low.id)
                continue
            self.retype(low, tid, regenerate=self.ws.get(tid) is not None)

    # --- new measurement --------------------------------------------------------------------
    def measurement(self, observable: Element, ms: Element, name: str, description: str = "",
                    vtu_overrides: dict | None = None, constraints: list[str] | None = None) -> str:
        vtu_overrides = vtu_overrides or {}
        name = self.unique_name("logical", name)
        axis_ids = []
        if ms.type == "logical.MeasurementSystem":
            for i, msa_id in enumerate(ms.refs("measurementSystemAxis")):
                msa = self.ws.get(msa_id)
                if msa is None:
                    continue
                refs = {"measurementSystemAxis": [msa_id]}
                if vtu_overrides.get(msa_id):
                    ov = vtu_overrides[msa_id]
                    refs["valueTypeUnit"] = ov if isinstance(ov, list) else [ov]
                an = self.unique_name("logical", f"{name}_{lower_camel(msa.name).capitalize()}Axis"
                                      if len(ms.refs("measurementSystemAxis")) > 1 else f"{name}_Axis")
                axis_ids.append(self.create("logical.MeasurementAxis", self.pk["logical"], "element",
                                            {"name": an, "description": f"Axis of {name}"}, refs))
        refs = {"measurementSystem": [ms.id], "realizes": [observable.id]}
        if axis_ids:
            refs["measurementAxis"] = axis_ids
        mid = self.create("logical.Measurement", self.pk["logical"], "element",
                          {"name": name, "description": description}, refs)
        for txt in constraints or []:
            if txt.strip():
                self.plan.commands.append({"op": "create", "type": "logical.MeasurementConstraint", "parent": mid,
                                           "feature": "constraint", "id": self.tmp(),
                                           "attrs": {"constraintText": txt.strip()}})
        return mid


# ---------------------------------------------------------------------------------------------
# Realization view (CDM | LDM | PDM side by side for one Entity)
# ---------------------------------------------------------------------------------------------

def _char_info(ws: Workspace, c: Element) -> dict:
    from ..metamodel import metamodel
    t = ws.get(c.ref("type"))
    rz = ws.get(c.ref("realizes"))
    info = {"id": c.id, "kind": c.meta.name, "rolename": c.attrs.get("rolename", ""),
            "lower": c.get_int("lowerBound", 1), "upper": c.get_int("upperBound", 1),
            "type": ({"id": t.id, "name": t.label(), "type": t.type, "metatype": t.meta.name, "sdm": ws.is_sdm(t),
                      "deprecated": is_deprecated(t) if t.meta.is_element else False} if t else None),
            "realizes": c.ref("realizes"), "realizesName": rz.label() if rz is not None else None,
            "precision": c.attrs.get("precision"), "description": c.attrs.get("description", ""),
            "numeric": bool(t is not None and metamodel().is_kind_of(t.type, "platform.Number"))}
    if c.meta.name == "Participant":
        info["path"] = len(list(c.child("path").iter())) if c.child("path") is not None else 0
        info["source"] = [c.get_int("sourceLowerBound", 0), c.get_int("sourceUpperBound", -1)]
    return info


def _entity_block(ws: Workspace, ent: Element, up_ids: set[str], down: dict) -> dict:
    """Characteristics of ``ent`` grouped by the id they realize; the rest are orphans."""
    from ..rules.helpers import all_chars
    chars: dict[str, list] = {}
    orphans = []
    for ch in local_chars(ent):
        info = _char_info(ws, ch)
        info["down"] = down.get(ch.id)
        if ch.ref("realizes") in up_ids:
            chars.setdefault(ch.ref("realizes"), []).append(info)
        else:
            orphans.append(info)
    sup = ws.get(ent.ref("specializes"))
    return {"id": ent.id, "name": ent.name, "type": ent.type, "metatype": ent.meta.name, "down": down.get(ent.id),
            "description": ent.description, "specializes": sup.name if sup else None,
            "chars": chars, "orphans": orphans,
            "rolenames": [x.attrs.get("rolename", "") for x in all_chars(ws, ent) if x.attrs.get("rolename")]}


def slice_view(ws: Workspace, entity: Element, notes: dict | None = None) -> dict:
    """Realization view for an Entity at any level, resolved to its conceptual root."""
    from ..rules.helpers import all_chars
    down = (notes or {}).get("downselect", {})
    c = entity
    while c is not None and c.level != "conceptual":
        c = ws.get(c.ref("realizes"))
    if c is None:
        c = entity
    rows = []
    for ch in local_chars(c):
        info = _char_info(ws, ch)
        rows.append({"conceptual": info, "down": down.get(ch.id)})
    sup = ws.get(c.ref("specializes"))
    inherited = [_char_info(ws, x) for x in all_chars(ws, sup)] if sup is not None else []
    c_ids = {r["conceptual"]["id"] for r in rows}
    logical = []
    for le in [e for e in ws.realized_by(c.id) if e.is_kind("logical.Entity") and not ws.is_sdm(e)]:
        lb = _entity_block(ws, le, c_ids, down)
        l_ids = {x["id"] for v in lb["chars"].values() for x in v} | {x["id"] for x in lb["orphans"]}
        lb["platform"] = [_entity_block(ws, pe, l_ids, down)
                          for pe in ws.realized_by(le.id) if pe.is_kind("platform.Entity") and not ws.is_sdm(pe)]
        logical.append(lb)
    return {"entity": {"id": c.id, "name": c.name, "type": c.type, "metatype": c.meta.name,
                       "description": c.description, "specializes": sup.name if sup else None,
                       "specializesId": sup.id if sup else None,
                       "basisEntity": [ws.get(b).name for b in c.refs("basisEntity") if ws.get(b)],
                       "rolenames": [x.attrs.get("rolename", "") for x in all_chars(ws, c) if x.attrs.get("rolename")]},
            "rows": rows, "inherited": inherited, "logical": logical, "down": down.get(c.id),
            "isAssociation": c.type.endswith("Association")}
