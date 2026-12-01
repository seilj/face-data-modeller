"""UDDL 1.1 metamodel loaded from the normative EMOF (UDDL 1.1 Chapter 7).

The file ``uddl11_emof.xmi`` is extracted verbatim from UDDL 1.1 Ch.7 (page headers removed).
Nothing in this module is hand-written metamodel knowledge: classes, features, multiplicities,
defaults and containment flags all come from the EMOF.  The only extension is the FACE 3.1
``face.ArchitectureModel`` wrapper, which is the root element of every ``.face`` file
(confirmed from the SDM 3.1.10 file) but is defined in the FACE Technical Standard, not UDDL.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import cached_property
from importlib import resources
from typing import Iterable

from defusedxml import ElementTree as DET

XMI_NS = "http://www.omg.org/XMI"
FACE_NS = "http://www.opengroup.us/face/3.1"
_X = "{%s}" % XMI_NS

# EMOF package id -> (short package key, XMI prefix, namespace URI)
PACKAGES = {
    "datamodel": ("datamodel", "datamodel", "http://www.opengroup.us/datamodel/1.0"),
    "datamodel.conceptual": ("conceptual", "conceptual", "http://www.opengroup.us/datamodel/conceptual/1.0"),
    "datamodel.logical": ("logical", "logical", "http://www.opengroup.us/datamodel/logical/1.0"),
    "datamodel.platform": ("platform", "platform", "http://www.opengroup.us/datamodel/platform/1.0"),
}
NS_BY_PREFIX = {p[1]: p[2] for p in PACKAGES.values()}
NS_BY_PREFIX["face"] = FACE_NS
NS_BY_PREFIX["xmi"] = XMI_NS
PKG_BY_URI = {p[2]: p[0] for p in PACKAGES.values()}
PKG_BY_URI[FACE_NS] = "face"

PRIMITIVES = {"String", "Integer", "Boolean", "Float"}
LEVELS = ("conceptual", "logical", "platform")


@dataclass
class Feature:
    name: str
    owner: str
    type: str  # class key or primitive name
    lower: int
    upper: int  # -1 == unbounded
    composite: bool
    default: str | None
    ordered: bool

    @property
    def is_primitive(self) -> bool:
        return self.type in PRIMITIVES

    @property
    def is_reference(self) -> bool:
        return not self.is_primitive and not self.composite

    @property
    def is_containment(self) -> bool:
        return not self.is_primitive and self.composite

    @property
    def many(self) -> bool:
        return self.upper == -1 or self.upper > 1

    @property
    def required(self) -> bool:
        return self.lower >= 1

    def to_dict(self) -> dict:
        return {
            "name": self.name, "owner": self.owner, "type": self.type, "lower": self.lower,
            "upper": self.upper, "kind": "attribute" if self.is_primitive else (
                "containment" if self.composite else "reference"),
            "default": self.default, "ordered": self.ordered, "many": self.many,
        }


@dataclass
class MetaClass:
    key: str  # e.g. "conceptual.Entity"
    name: str
    package: str  # datamodel | conceptual | logical | platform | face
    abstract: bool
    supers: list[str]
    own_features: list[Feature]
    mm: "Metamodel" = field(repr=False, default=None)  # type: ignore[assignment]

    @property
    def xmi_type(self) -> str:
        prefix = "face" if self.package == "face" else PACKAGES["datamodel" if self.package == "datamodel" else f"datamodel.{self.package}"][1]
        return f"{prefix}:{self.name}"

    @cached_property
    def ancestors(self) -> list[str]:
        """Self first, then supertypes (depth-first, duplicates removed)."""
        out: list[str] = []
        stack = [self.key]
        while stack:
            k = stack.pop(0)
            if k in out:
                continue
            out.append(k)
            stack.extend(self.mm.classes[k].supers)
        return out

    @cached_property
    def features(self) -> dict[str, Feature]:
        """All features including inherited, supertypes' features first."""
        result: dict[str, Feature] = {}
        for sup in self.supers:
            for f in self.mm.classes[sup].features.values():
                result.setdefault(f.name, f)
        for f in self.own_features:
            result[f.name] = f
        return result

    def is_kind_of(self, other: str) -> bool:
        return other in self.ancestors

    @property
    def is_element(self) -> bool:
        """True for subclasses of datamodel.Element (have name/description)."""
        return self.is_kind_of("datamodel.Element")

    @property
    def level(self) -> str | None:
        return self.package if self.package in LEVELS else None

    def to_dict(self) -> dict:
        return {
            "key": self.key, "name": self.name, "package": self.package, "abstract": self.abstract,
            "supers": self.supers, "ancestors": self.ancestors, "xmiType": self.xmi_type,
            "isElement": self.is_element,
            "features": [f.to_dict() for f in self.features.values()],
            "concreteSubtypes": self.mm.concrete_subtypes(self.key),
        }


def _key_from_emof_id(eid: str) -> str:
    # datamodel.DataModel -> datamodel.DataModel ; datamodel.conceptual.Entity -> conceptual.Entity
    parts = eid.split(".")
    if len(parts) == 2:
        return eid
    return ".".join(parts[1:])


_PRIM_MAP = {"String": "String", "Integer": "Integer", "Boolean": "Boolean", "ecore.EFloat": "Float"}


class Metamodel:
    def __init__(self, classes: dict[str, MetaClass]):
        self.classes = classes
        for c in classes.values():
            c.mm = self
        self._by_xmi = {c.xmi_type: c for c in classes.values()}
        self._sub_cache: dict[str, list[str]] = {}

    # --- lookup -----------------------------------------------------------
    def get(self, key: str) -> MetaClass:
        return self.classes[key]

    def by_xmi_type(self, xmi_type: str) -> MetaClass | None:
        return self._by_xmi.get(xmi_type)

    def by_uri_name(self, uri: str, name: str) -> MetaClass | None:
        pkg = PKG_BY_URI.get(uri)
        if pkg is None:
            return None
        key = f"datamodel.{name}" if pkg == "datamodel" else f"{pkg}.{name}"
        return self.classes.get(key)

    def is_kind_of(self, key: str, other: str) -> bool:
        c = self.classes.get(key)
        return bool(c and c.is_kind_of(other))

    def concrete_subtypes(self, key: str) -> list[str]:
        if key not in self._sub_cache:
            self._sub_cache[key] = sorted(
                c.key for c in self.classes.values() if not c.abstract and c.is_kind_of(key))
        return self._sub_cache[key]

    def __iter__(self) -> Iterable[MetaClass]:
        return iter(self.classes.values())

    # --- loading ----------------------------------------------------------
    @classmethod
    def load(cls) -> "Metamodel":
        data = resources.files("facemodeler.metamodel").joinpath("uddl11_emof.xmi").read_bytes()
        root = DET.fromstring(data)
        classes: dict[str, MetaClass] = {}

        def walk(pkg_el, pkg_id: str):
            pkg_key = PACKAGES[pkg_id][0]
            for ch in pkg_el:
                if ch.tag == "ownedType":
                    eid = ch.get(_X + "id")
                    key = _key_from_emof_id(eid)
                    feats = []
                    for a in ch.findall("ownedAttribute"):
                        t = a.get("type")
                        if t is None:
                            href = a.find("type").get("href")
                            t = _PRIM_MAP[href.split("#")[-1]]
                        else:
                            t = _key_from_emof_id(t)
                        up = a.get("upper", "1")
                        feats.append(Feature(
                            name=a.get("name"), owner=key, type=t, lower=int(a.get("lower", "1")),
                            upper=-1 if up == "*" else int(up), composite=a.get("isComposite") == "true",
                            default=a.get("default"), ordered=a.get("isOrdered") == "true"))
                    classes[key] = MetaClass(
                        key=key, name=ch.get("name"), package=pkg_key,
                        abstract=ch.get("isAbstract") == "true",
                        supers=[_key_from_emof_id(s) for s in (ch.get("superClass") or "").split()],
                        own_features=feats)
                elif ch.tag == "nestedPackage":
                    walk(ch, ch.get(_X + "id"))

        walk(root, root.get(_X + "id"))
        # FACE 3.1 root wrapper (not part of UDDL). Only its `dm` feature is interpreted;
        # every other child (UoP/Integration/Traceability models) is passed through untouched.
        classes["face.ArchitectureModel"] = MetaClass(
            key="face.ArchitectureModel", name="ArchitectureModel", package="face", abstract=False,
            supers=["datamodel.Element"],
            own_features=[Feature("dm", "face.ArchitectureModel", "datamodel.DataModel", 0, -1, True, None, False)])
        return cls(classes)


_MM: Metamodel | None = None


def metamodel() -> Metamodel:
    global _MM
    if _MM is None:
        _MM = Metamodel.load()
    return _MM
