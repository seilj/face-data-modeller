""".face (XMI 2.0) writer.

Serialisation rules (derived from the SDM 3.1.10 file and UDDL 1.1 Ch.7):
* containment features -> nested elements named after the feature, with ``xmi:type`` and ``xmi:id``
* primitive and reference features -> XML attributes; multi-valued references are a
  space-separated list of ``xmi:id`` values (order preserved)
* multi-valued primitive features (``equation``) -> repeated child elements (XMI default)
* output is deterministic: attribute order = (xmi:type, xmi:id, then document/feature order),
  two-space indentation, UTF-8 with XML declaration.
The XML is built with ``xml.etree.ElementTree`` – never by string concatenation.
"""
from __future__ import annotations

import copy
import xml.etree.ElementTree as ET
from pathlib import Path

from ..metamodel import FACE_NS, XMI_NS, metamodel
from ..metamodel.meta import NS_BY_PREFIX
from ..model import Element, Model, Raw

_X = "{%s}" % XMI_NS


def _prefix_for(model: Model, uri: str, default: str) -> str:
    for p, u in model.nsmap.items():
        if u == uri and p:
            return p
    return default


def _xmi_type(model: Model, el: Element) -> str:
    mc = el.meta
    default_prefix, local = mc.xmi_type.split(":", 1)
    uri = NS_BY_PREFIX[default_prefix]
    return f"{_prefix_for(model, uri, default_prefix)}:{local}"


def _qualify(model: Model, key: str) -> str:
    if ":" in key and not key.startswith("{"):
        prefix, local = key.split(":", 1)
        uri = model.nsmap.get(prefix) or NS_BY_PREFIX.get(prefix)
        if uri:
            return "{%s}%s" % (uri, local)
    return key


def _build(model: Model, el: Element, parent_et: ET.Element | None) -> ET.Element:
    attrib: dict[str, str] = {}
    if parent_et is not None:
        attrib[_X + "type"] = _xmi_type(model, el)
    else:
        if "xmi:version" in el.attrs:
            attrib[_X + "version"] = el.attrs["xmi:version"]
    attrib[_X + "id"] = el.id
    many_prims: list[tuple[str, list[str]]] = []
    for k, v in el.attrs.items():
        if k == "xmi:version" and parent_et is None:
            continue
        if isinstance(v, list):
            many_prims.append((k, v))
            continue
        if v is None:
            continue
        attrib[_qualify(model, k)] = str(v)
    if parent_et is None:
        if el.type == "face.ArchitectureModel":
            tag = "{%s}ArchitectureModel" % FACE_NS
        else:
            tag = "{%s}%s" % (NS_BY_PREFIX["datamodel"], el.meta.name)
        node = ET.Element(tag, attrib)
    else:
        node = ET.SubElement(parent_et, el.feature, attrib)
    for k, values in many_prims:
        for v in values:
            sub = ET.SubElement(node, k)
            sub.text = v
    for c in el.contents:
        if isinstance(c, Element):
            _build(model, c, node)
        else:
            node.append(copy.deepcopy(c.et))
    return node


def _collect(et: ET.Element, uris: set[str], prefixes: set[str]) -> None:
    for e in et.iter():
        if isinstance(e.tag, str) and e.tag.startswith("{"):
            uris.add(e.tag[1:].split("}", 1)[0])
        for k, v in e.attrib.items():
            if k.startswith("{"):
                uris.add(k[1:].split("}", 1)[0])
            if k == _X + "type" and ":" in v:
                prefixes.add(v.split(":", 1)[0])


def to_etree(model: Model) -> ET.Element:
    root = _build(model, model.root, None)
    nsmap = dict(NS_BY_PREFIX)
    nsmap.update({p: u for p, u in model.nsmap.items() if p})
    for p, u in nsmap.items():
        try:
            ET.register_namespace(p, u)
        except ValueError:
            pass
    uris: set[str] = set()
    prefixes: set[str] = set()
    _collect(root, uris, prefixes)
    # Prefixes used inside xmi:type values must be declared even though no element/attribute
    # name uses them (ElementTree would otherwise drop them).
    literal = {}
    for p in sorted(prefixes):
        u = nsmap.get(p)
        if u and u not in uris:
            literal["xmlns:" + p] = u
    if literal:
        items = list(root.attrib.items())
        root.attrib.clear()
        root.attrib.update(literal)
        root.attrib.update(items)
    return root


def write_face(model: Model, path: str | Path | None = None, indent: str = "  ") -> bytes:
    root = to_etree(model)
    ET.indent(root, space=indent)
    data = ET.tostring(root, encoding="UTF-8", xml_declaration=True)
    data = data.replace(b"<?xml version='1.0' encoding='UTF-8'?>", b'<?xml version="1.0" encoding="UTF-8"?>', 1)
    if not data.endswith(b"\n"):
        data += b"\n"
    if path is not None:
        p = Path(path)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_bytes(data)
        tmp.replace(p)
    return data
