"""In-memory model: generic, metamodel-driven elements.

Design notes
------------
* Every XML attribute of an element (other than ``xmi:id``/``xmi:type``) is kept verbatim as a
  string in ``attrs`` (in document order).  Single- and multi-valued references are stored the
  way XMI stores them: a space-separated list of ``xmi:id`` values.  Keeping raw strings makes
  import → export lossless; typed accessors interpret them on demand.
* Multi-valued primitive features (e.g. ``equation`` 1..*) are kept as ``list[str]``.
* ``contents`` keeps containment children in document order.  Children that are not understood
  (unknown tags/types) are kept as :class:`Raw` nodes and written back unchanged.
* All mutations go through :class:`Model` methods so that every change is recorded in the
  active change log (used for undo/redo).
"""
from __future__ import annotations

import copy
import uuid
from dataclasses import dataclass
from typing import Any, Callable, Iterator
from xml.etree.ElementTree import Element as ETElement

from ..metamodel import metamodel


IMPLICIT_DEFAULTS = {"Integer": "0", "Float": "0.0", "Boolean": "false"}


def new_id() -> str:
    """UDDL Ch.4 #2: every element uses a unique UUID as ``xmi:id``."""
    return str(uuid.uuid4())


class Raw:
    """Pass-through XML subtree that the tool does not interpret."""

    __slots__ = ("et", "parent", "feature")

    def __init__(self, et: ETElement):
        self.et = et
        self.parent: Element | None = None
        self.feature = et.tag

    @property
    def id(self) -> str | None:
        return self.et.get("{http://www.omg.org/XMI}id")

    def clone(self) -> "Raw":
        return Raw(copy.deepcopy(self.et))


class Element:
    __slots__ = ("id", "type", "attrs", "contents", "parent", "feature", "readonly", "__weakref__")

    def __init__(self, id: str, type: str, attrs: dict[str, Any] | None = None):
        self.id = id
        self.type = type
        self.attrs: dict[str, Any] = attrs or {}
        self.contents: list[Element | Raw] = []
        self.parent: Element | None = None
        self.feature: str | None = None
        self.readonly = False

    # --- metamodel ----------------------------------------------------------
    @property
    def meta(self):
        return metamodel().get(self.type)

    def is_kind(self, key: str) -> bool:
        return metamodel().is_kind_of(self.type, key)

    @property
    def level(self) -> str | None:
        return self.meta.level

    # --- attribute access ---------------------------------------------------
    @property
    def name(self) -> str:
        return self.attrs.get("name", "") or ""

    @property
    def description(self) -> str:
        return self.attrs.get("description", "") or ""

    def get(self, key: str, default: Any = None) -> Any:
        v = self.attrs.get(key)
        if v is None:
            f = self.meta.features.get(key)
            if f is not None and f.is_primitive:
                if f.default is not None:
                    return f.default
                # XMI/EMF omit attributes equal to the implicit type default (seen in SDM 3.1.10,
                # e.g. IntegerRangeConstraint without lowerBound == 0).
                implicit = IMPLICIT_DEFAULTS.get(f.type)
                if implicit is not None:
                    return implicit
            return default
        return v

    def get_int(self, key: str, default: int | None = None) -> int | None:
        v = self.get(key)
        if v is None or v == "":
            return default
        try:
            return int(str(v).strip())
        except ValueError:
            try:
                return int(float(str(v)))
            except ValueError:
                return default

    def get_float(self, key: str, default: float | None = None) -> float | None:
        v = self.get(key)
        if v is None or v == "":
            return default
        try:
            return float(str(v).strip())
        except ValueError:
            return default

    def get_bool(self, key: str, default: bool | None = None) -> bool | None:
        v = self.get(key)
        if v is None or v == "":
            return default
        return str(v).strip().lower() == "true"

    def ref(self, key: str) -> str | None:
        v = self.attrs.get(key)
        if not v:
            return None
        parts = str(v).split()
        return parts[0] if parts else None

    def refs(self, key: str) -> list[str]:
        v = self.attrs.get(key)
        if not v:
            return []
        return str(v).split()

    # --- tree ---------------------------------------------------------------
    def children(self, feature: str | None = None) -> list["Element"]:
        return [c for c in self.contents if isinstance(c, Element) and (feature is None or c.feature == feature)]

    def raws(self) -> list[Raw]:
        return [c for c in self.contents if isinstance(c, Raw)]

    def child(self, feature: str) -> "Element | None":
        for c in self.contents:
            if isinstance(c, Element) and c.feature == feature:
                return c
        return None

    def iter(self) -> Iterator["Element"]:
        yield self
        for c in self.contents:
            if isinstance(c, Element):
                yield from c.iter()

    def ancestors(self) -> Iterator["Element"]:
        p = self.parent
        while p is not None:
            yield p
            p = p.parent

    def label(self) -> str:
        """Human readable label (name, rolename or type)."""
        if self.attrs.get("name"):
            return self.attrs["name"]
        if self.attrs.get("rolename"):
            return self.attrs["rolename"]
        if self.attrs.get("constraintText"):
            return self.attrs["constraintText"]
        return self.meta.name

    def path_label(self) -> str:
        parts = [self.label()]
        for a in self.ancestors():
            if a.type in ("face.ArchitectureModel",):
                break
            parts.append(a.label())
        return " / ".join(reversed(parts))

    def __repr__(self) -> str:
        return f"<{self.type} {self.label()!r} {self.id}>"


@dataclass
class Change:
    kind: str  # insert | remove | set
    target: str  # element id (parent id for insert/remove)
    key: str | None = None  # feature for insert/remove, attribute for set
    index: int | None = None
    node: Any = None  # Element/Raw for insert/remove
    old: Any = None
    new: Any = None


class Model:
    """A single .face document (root is face:ArchitectureModel or datamodel:DataModel)."""

    def __init__(self, root: Element, nsmap: dict[str, str] | None = None, readonly: bool = False):
        self.root = root
        self.nsmap = dict(nsmap or {})
        self.readonly = readonly
        self.index: dict[str, Element] = {}
        self.duplicate_ids: list[str] = []
        self._log: list[Change] | None = None
        self.version = 0
        self.listeners: list[Callable[["Model"], None]] = []
        self.reindex()

    # --- indexing -----------------------------------------------------------
    def reindex(self) -> None:
        self.index.clear()
        self.duplicate_ids.clear()
        for el in self.root.iter():
            if el.id in self.index:
                self.duplicate_ids.append(el.id)
            self.index[el.id] = el
            el.readonly = self.readonly

    def get(self, id: str | None) -> Element | None:
        if id is None:
            return None
        return self.index.get(id)

    def __contains__(self, id: str) -> bool:
        return id in self.index

    def elements(self) -> Iterator[Element]:
        return self.root.iter()

    def data_models(self) -> list[Element]:
        if self.root.type == "datamodel.DataModel":
            return [self.root]
        return self.root.children("dm")

    # --- change log -----------------------------------------------------------
    def begin(self) -> None:
        self._log = []

    def end(self) -> list[Change]:
        log, self._log = self._log or [], None
        self.version += 1
        return log

    def _record(self, ch: Change) -> None:
        if self._log is not None:
            self._log.append(ch)

    # --- mutations ------------------------------------------------------------
    def set_attr(self, el: Element, key: str, value: Any) -> None:
        old = el.attrs.get(key)
        if value is None or (isinstance(value, list) and not value):
            if key not in el.attrs:
                return
            del el.attrs[key]
        else:
            if old == value:
                return
            el.attrs[key] = value
        self._record(Change("set", el.id, key, old=old, new=value))

    def insert(self, parent: Element, feature: str, node: Element | Raw, index: int | None = None) -> None:
        node.parent = parent
        node.feature = feature
        if index is None or index > len(parent.contents):
            index = len(parent.contents)
        parent.contents.insert(index, node)
        if isinstance(node, Element):
            for e in node.iter():
                self.index[e.id] = e
                e.readonly = self.readonly
        self._record(Change("insert", parent.id, feature, index=index, node=node))

    def remove(self, node: Element | Raw) -> int:
        parent = node.parent
        assert parent is not None
        idx = parent.contents.index(node)
        parent.contents.pop(idx)
        if isinstance(node, Element):
            for e in node.iter():
                self.index.pop(e.id, None)
        self._record(Change("remove", parent.id, node.feature, index=idx, node=node))
        node.parent = None
        return idx

    # --- undo / redo ----------------------------------------------------------
    def revert(self, changes: list[Change]) -> None:
        for ch in reversed(changes):
            if ch.kind == "set":
                el = self.index[ch.target]
                if ch.old is None:
                    el.attrs.pop(ch.key, None)
                else:
                    el.attrs[ch.key] = ch.old
            elif ch.kind == "insert":
                node = ch.node
                parent = self.index[ch.target]
                parent.contents.remove(node)
                if isinstance(node, Element):
                    for e in node.iter():
                        self.index.pop(e.id, None)
                node.parent = None
            elif ch.kind == "remove":
                parent = self.index[ch.target]
                node = ch.node
                node.parent = parent
                parent.contents.insert(ch.index, node)
                if isinstance(node, Element):
                    for e in node.iter():
                        self.index[e.id] = e
        self.version += 1

    def replay(self, changes: list[Change]) -> None:
        for ch in changes:
            if ch.kind == "set":
                el = self.index[ch.target]
                if ch.new is None or (isinstance(ch.new, list) and not ch.new):
                    el.attrs.pop(ch.key, None)
                else:
                    el.attrs[ch.key] = ch.new
            elif ch.kind == "insert":
                parent = self.index[ch.target]
                node = ch.node
                node.parent = parent
                node.feature = ch.key
                parent.contents.insert(ch.index, node)
                if isinstance(node, Element):
                    for e in node.iter():
                        self.index[e.id] = e
            elif ch.kind == "remove":
                node = ch.node
                parent = self.index[ch.target]
                parent.contents.remove(node)
                if isinstance(node, Element):
                    for e in node.iter():
                        self.index.pop(e.id, None)
                node.parent = None
        self.version += 1


def clone_element(el: Element, fresh_ids: bool = False) -> Element:
    """Deep copy of an element subtree (optionally with new ids)."""
    new = Element(new_id() if fresh_ids else el.id, el.type, dict(el.attrs))
    for k, v in list(new.attrs.items()):
        if isinstance(v, list):
            new.attrs[k] = list(v)
    for c in el.contents:
        if isinstance(c, Element):
            cc = clone_element(c, fresh_ids)
        else:
            cc = c.clone()
        cc.parent = new
        cc.feature = c.feature
        new.contents.append(cc)
    new.feature = el.feature
    return new
