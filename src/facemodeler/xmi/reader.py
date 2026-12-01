""".face (XMI 2.0) reader.

* Uses ``defusedxml`` (DTDs, entity expansion and external references are refused).
* Interprets elements according to the UDDL EMOF metamodel; anything it does not understand
  is preserved as a :class:`~facemodeler.model.Raw` node so export is lossless.
"""
from __future__ import annotations

import io
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree.ElementTree import Element as ETElement

from defusedxml import ElementTree as DET

from ..metamodel import FACE_NS, XMI_NS, metamodel
from ..metamodel.meta import NS_BY_PREFIX, PKG_BY_URI
from ..model import Element, Model, Raw, new_id

_X = "{%s}" % XMI_NS
MAX_BYTES_DEFAULT = 64 * 1024 * 1024


class FaceReadError(ValueError):
    pass


@dataclass
class ReadReport:
    unsupported: list[dict] = field(default_factory=list)  # passthrough nodes
    generated_ids: list[str] = field(default_factory=list)
    duplicate_ids: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"unsupported": self.unsupported[:200], "unsupportedCount": len(self.unsupported),
                "generatedIds": self.generated_ids[:200], "duplicateIds": self.duplicate_ids[:200]}


def _load_bytes(source: bytes | str | Path, max_bytes: int) -> bytes:
    if isinstance(source, (bytes, bytearray)):
        data = bytes(source)
    else:
        p = Path(source)
        if p.stat().st_size > max_bytes:
            raise FaceReadError(f"파일이 너무 큽니다 ({p.stat().st_size} bytes > {max_bytes}).")
        data = p.read_bytes()
    if len(data) > max_bytes:
        raise FaceReadError(f"파일이 너무 큽니다 ({len(data)} bytes > {max_bytes}).")
    return data


def read_face(source: bytes | str | Path, readonly: bool = False,
              max_bytes: int = MAX_BYTES_DEFAULT) -> tuple[Model, ReadReport]:
    data = _load_bytes(source, max_bytes)
    nsmap: dict[str, str] = {}
    root_et: ETElement | None = None
    try:
        it = DET.iterparse(io.BytesIO(data), events=("start-ns", "end"))
        for ev, payload in it:
            if ev == "start-ns":
                prefix, uri = payload
                nsmap.setdefault(prefix, uri)
            else:
                root_et = payload
    except Exception as exc:  # defusedxml raises its own subclasses for forbidden constructs
        raise FaceReadError(f"XML 파싱 실패: {exc}") from exc
    if root_et is None:
        raise FaceReadError("빈 XML 문서입니다.")

    mm = metamodel()
    report = ReadReport()
    uri_to_prefix = {v: k for k, v in nsmap.items()}

    def resolve_type(xt: str | None) -> str | None:
        if not xt or ":" not in xt:
            return None
        prefix, local = xt.split(":", 1)
        uri = nsmap.get(prefix) or NS_BY_PREFIX.get(prefix)
        if uri is None:
            return None
        if uri == FACE_NS:
            return f"face.{local}" if f"face.{local}" in mm.classes else None
        mc = mm.by_uri_name(uri, local)
        return mc.key if mc else None

    def attr_key(k: str) -> str:
        if k.startswith("{"):
            uri, local = k[1:].split("}", 1)
            prefix = uri_to_prefix.get(uri) or next((p for p, u in NS_BY_PREFIX.items() if u == uri), None)
            return f"{prefix}:{local}" if prefix else k
        return k

    def build(et: ETElement, type_key: str) -> Element:
        eid = et.get(_X + "id")
        if not eid:
            eid = new_id()
            report.generated_ids.append(eid)
        el = Element(eid, type_key)
        for k, v in et.attrib.items():
            if k in (_X + "id", _X + "type"):
                continue
            el.attrs[attr_key(k)] = v
        feats = mm.get(type_key).features
        for ch in et:
            tag = ch.tag
            if not isinstance(tag, str):
                continue  # comments / processing instructions
            f = None if tag.startswith("{") else feats.get(tag)
            if f is None:
                _raw(el, ch, "unknown feature")
                continue
            if f.is_primitive:
                text = (ch.text or "")
                if f.many:
                    el.attrs.setdefault(tag, [])
                    if isinstance(el.attrs[tag], list):
                        el.attrs[tag].append(text)
                    else:
                        _raw(el, ch, "mixed primitive encoding")
                else:
                    el.attrs[tag] = text
                continue
            if f.is_reference:
                _raw(el, ch, "reference as element (href/idref) is not interpreted")
                continue
            xt = ch.get(_X + "type")
            ck = resolve_type(xt) if xt else (f.type if not mm.get(f.type).abstract else None)
            if ck is None or not mm.is_kind_of(ck, f.type) or mm.get(ck).abstract:
                _raw(el, ch, f"unsupported type {xt!r} for feature {tag}")
                continue
            child = build(ch, ck)
            child.parent = el
            child.feature = tag
            el.contents.append(child)
        return el

    def _raw(parent: Element, ch: ETElement, reason: str) -> None:
        r = Raw(ch)
        r.parent = parent
        parent.contents.append(r)
        report.unsupported.append({"parent": parent.id, "tag": ch.tag, "xmiType": ch.get(_X + "type"),
                                   "id": ch.get(_X + "id"), "reason": reason})

    root_type = None
    if root_et.tag == "{%s}ArchitectureModel" % FACE_NS:
        root_type = "face.ArchitectureModel"
    else:
        rt = resolve_type(root_et.get(_X + "type"))
        if rt is None and root_et.tag.startswith("{"):
            uri, local = root_et.tag[1:].split("}", 1)
            mc = mm.by_uri_name(uri, local)
            rt = mc.key if mc else None
        if rt == "datamodel.DataModel":
            root_type = rt
    if root_type is None:
        raise FaceReadError(
            f"루트 요소가 face:ArchitectureModel 또는 datamodel:DataModel이 아닙니다: {root_et.tag}")
    root = build(root_et, root_type)
    model = Model(root, nsmap, readonly=readonly)
    model.root_tag = root_et.tag  # type: ignore[attr-defined]
    report.duplicate_ids = list(model.duplicate_ids)
    # store PKG map for writer
    model.source_prefixes = {PKG_BY_URI.get(u, u): p for p, u in nsmap.items()}  # type: ignore[attr-defined]
    return model, report
