"""Command API – the single write path for UI edits, AI proposals, scaffolding and undo/redo.

A command list is applied atomically: on any error, every change is rolled back.

Command shapes::

    {"op": "create", "type": "conceptual.Entity", "parent": "<id>", "feature": "element",
     "id": "$tmp" (optional temp id), "attrs": {...}, "refs": {"basisEntity": ["<id>"]}, "index": 0}
    {"op": "update", "id": "<id>", "attrs": {"name": "X", "description": None}, "refs": {"type": "<id>"}}
    {"op": "delete", "id": "<id>"}
    {"op": "move", "id": "<id>", "parent": "<id>", "feature": "element", "index": 2}

Temp ids (``$name``) may be used by later commands in the same batch.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..metamodel import metamodel
from ..model import Change, Element, new_id
from ..model.workspace import Workspace


class CommandError(ValueError):
    def __init__(self, ko: str, en: str | None = None, index: int | None = None):
        super().__init__(en or ko)
        self.ko = ko
        self.en = en or ko
        self.index = index

    def to_dict(self) -> dict:
        return {"ko": self.ko, "en": self.en, "index": self.index}


def _to_str(v: Any) -> Any:
    if v is None:
        return None
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        if isinstance(v, float) and v.is_integer() and abs(v) < 1e15:
            return repr(v)
        return str(v)
    if isinstance(v, list):
        return [str(_to_str(x)) for x in v]
    return str(v)


@dataclass
class ApplyResult:
    changes: list[Change]
    mapping: dict[str, str] = field(default_factory=dict)
    created: list[str] = field(default_factory=list)
    touched: set[str] = field(default_factory=set)


def apply_commands(ws: Workspace, commands: list[dict]) -> ApplyResult:
    model = ws.user
    mm = metamodel()
    mapping: dict[str, str] = {}
    created: list[str] = []
    touched: set[str] = set()

    def rid(x: Any) -> Any:
        if isinstance(x, str) and x.startswith("$"):
            if x not in mapping:
                raise CommandError(f"임시 id '{x}'가 먼저 생성되지 않았습니다.", f"Temp id {x!r} is not defined yet.")
            return mapping[x]
        return x

    def user_el(id_: Any, what: str) -> Element:
        id_ = rid(id_)
        el = model.get(id_)
        if el is None:
            if ws.get(id_) is not None:
                raise CommandError(f"SDM 요소는 읽기 전용이라 {what}할 수 없습니다.", f"SDM elements are read-only ({what}).")
            raise CommandError(f"요소 '{id_}'를 찾을 수 없습니다.", f"Element {id_!r} not found.")
        return el

    def set_attrs(el: Element, attrs: dict | None):
        if not attrs:
            return
        feats = el.meta.features
        for k, v in attrs.items():
            f = feats.get(k)
            if f is None or not f.is_primitive:
                raise CommandError(f"{el.meta.name}에는 속성 '{k}'가 없습니다.", f"{el.meta.name} has no attribute {k!r}.")
            sv = _to_str(v)
            if f.many and sv is not None and not isinstance(sv, list):
                sv = [sv]
            if not f.many and isinstance(sv, list):
                raise CommandError(f"'{k}'는 단일 값 속성입니다.", f"{k!r} is single-valued.")
            model.set_attr(el, k, sv)
        touched.add(el.id)

    def set_refs(el: Element, refs: dict | None):
        if not refs:
            return
        feats = el.meta.features
        for k, v in refs.items():
            f = feats.get(k)
            if f is None or not f.is_reference:
                raise CommandError(f"{el.meta.name}에는 참조 '{k}'가 없습니다.", f"{el.meta.name} has no reference {k!r}.")
            ids = [] if v is None else ([v] if isinstance(v, str) else list(v))
            ids = [rid(i) for i in ids if i]
            if not f.many and len(ids) > 1:
                raise CommandError(f"'{k}'에는 하나만 지정할 수 있습니다.", f"{k!r} accepts a single value.")
            for t in ids:
                tgt = ws.get(t)
                if tgt is None:
                    raise CommandError(f"'{k}' 대상 '{t}'를 찾을 수 없습니다.", f"Target {t!r} of {k!r} not found.")
                if not mm.is_kind_of(tgt.type, f.type):
                    raise CommandError(
                        f"'{k}'에는 {f.type.split('.')[-1]}만 지정할 수 있습니다 ('{tgt.label()}'은 {tgt.meta.name}).",
                        f"{k!r} requires {f.type}, got {tgt.type}.")
            model.set_attr(el, k, " ".join(ids) if ids else None)
        touched.add(el.id)

    model.begin()
    try:
        for i, cmd in enumerate(commands):
            op = cmd.get("op")
            try:
                if op == "create":
                    tkey = cmd.get("type")
                    mc = mm.classes.get(tkey or "")
                    if mc is None or mc.abstract:
                        raise CommandError(f"생성할 수 없는 type입니다: {tkey}", f"Cannot instantiate type {tkey!r}.")
                    parent = user_el(cmd.get("parent"), "하위 요소를 추가")
                    fname = cmd.get("feature")
                    f = parent.meta.features.get(fname or "")
                    if f is None or not f.is_containment:
                        raise CommandError(f"{parent.meta.name}에는 containment feature '{fname}'이(가) 없습니다.",
                                           f"{parent.meta.name} has no containment {fname!r}.")
                    if not mc.is_kind_of(f.type):
                        raise CommandError(f"{parent.meta.name}.{fname}에는 {f.type.split('.')[-1]}만 넣을 수 있습니다 "
                                           f"({mc.name} 불가).", f"{fname} accepts {f.type}, not {tkey}.")
                    if f.upper != -1 and len(parent.children(fname)) >= f.upper:
                        raise CommandError(f"'{fname}'은(는) 최대 {f.upper}개까지만 가능합니다.",
                                           f"{fname!r} allows at most {f.upper}.")
                    cid = cmd.get("id")
                    real = new_id()
                    if isinstance(cid, str) and cid.startswith("$"):
                        if cid in mapping:
                            raise CommandError(f"임시 id '{cid}'가 중복됩니다.", f"Duplicate temp id {cid!r}.")
                        mapping[cid] = real
                    elif cid:
                        if ws.get(cid) is not None:
                            raise CommandError(f"id '{cid}'가 이미 존재합니다.", f"id {cid!r} already exists.")
                        real = cid
                    el = Element(real, tkey)
                    if mc.is_element:
                        el.attrs["name"] = ""
                        el.attrs["description"] = ""
                    # explicit defaults for multiplicity-like attributes (written explicitly on export)
                    for fn, ft in mc.features.items():
                        if ft.is_primitive and ft.default not in (None, "") and fn not in ("name", "description"):
                            el.attrs[fn] = ft.default
                    model.insert(parent, fname, el, cmd.get("index"))
                    set_attrs(el, cmd.get("attrs"))
                    set_refs(el, cmd.get("refs"))
                    created.append(real)
                    touched.update({real, parent.id})
                elif op == "update":
                    el = user_el(cmd.get("id"), "수정")
                    set_attrs(el, cmd.get("attrs"))
                    set_refs(el, cmd.get("refs"))
                elif op == "delete":
                    el = user_el(cmd.get("id"), "삭제")
                    if el.parent is None or el is model.root:
                        raise CommandError("최상위 요소는 삭제할 수 없습니다.", "The root element cannot be deleted.")
                    dead = {e.id for e in el.iter()}
                    # remove dangling references from remaining user elements (change propagation)
                    for other in list(model.elements()):
                        if other.id in dead:
                            continue
                        for fname, f in other.meta.features.items():
                            if not f.is_reference:
                                continue
                            ids = other.refs(fname)
                            keep = [x for x in ids if x not in dead]
                            if len(keep) != len(ids):
                                model.set_attr(other, fname, " ".join(keep) if keep else None)
                                touched.add(other.id)
                    touched.add(el.parent.id)
                    model.remove(el)
                elif op == "move":
                    el = user_el(cmd.get("id"), "이동")
                    parent = user_el(cmd.get("parent"), "이동")
                    fname = cmd.get("feature") or el.feature
                    f = parent.meta.features.get(fname or "")
                    if f is None or not f.is_containment or not el.meta.is_kind_of(f.type):
                        raise CommandError("그 위치로 이동할 수 없습니다.", "Invalid move target.")
                    if any(a.id == el.id for a in [parent, *parent.ancestors()]):
                        raise CommandError("요소를 자기 하위로 이동할 수 없습니다.", "Cannot move an element into itself.")
                    old_parent = el.parent
                    model.remove(el)
                    model.insert(parent, fname, el, cmd.get("index"))
                    touched.update({el.id, parent.id, old_parent.id if old_parent else ""})
                else:
                    raise CommandError(f"알 수 없는 명령: {op}", f"Unknown op {op!r}.")
            except CommandError as e:
                e.index = i
                raise
    except Exception:
        changes = model.end()
        model.revert(changes)
        raise
    changes = model.end()
    ws.invalidate()
    return ApplyResult(changes, mapping, created, touched)


class History:
    def __init__(self, limit: int = 300):
        self.undo_stack: list[tuple[str, list[Change]]] = []
        self.redo_stack: list[tuple[str, list[Change]]] = []
        self.limit = limit

    def push(self, label: str, changes: list[Change]) -> None:
        if not changes:
            return
        self.undo_stack.append((label, changes))
        del self.undo_stack[:-self.limit]
        self.redo_stack.clear()

    def state(self) -> dict:
        return {"canUndo": bool(self.undo_stack), "canRedo": bool(self.redo_stack),
                "undoLabel": self.undo_stack[-1][0] if self.undo_stack else None,
                "redoLabel": self.redo_stack[-1][0] if self.redo_stack else None}
