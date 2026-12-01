"""Semantic XML comparison used for the round-trip guarantee.

Two documents are considered equal when, after parsing, every element has the same tag,
the same attributes (``xmi:type`` prefixes resolved to namespace URIs) and the same ordered
children; whitespace-only text and namespace-declaration placement are ignored.
"""
from __future__ import annotations

import io

from defusedxml import ElementTree as DET

from ..metamodel import XMI_NS

_XT = "{%s}type" % XMI_NS


def _parse(data: bytes):
    nsmap: dict[str, str] = {}
    root = None
    for ev, payload in DET.iterparse(io.BytesIO(data), events=("start-ns", "end")):
        if ev == "start-ns":
            nsmap.setdefault(payload[0], payload[1])
        else:
            root = payload
    return root, nsmap


def semantic_diff(a: bytes, b: bytes, limit: int = 20) -> list[str]:
    ra, na = _parse(a)
    rb, nb = _parse(b)
    diffs: list[str] = []

    def norm_attrs(el, ns):
        out = {}
        for k, v in el.attrib.items():
            if k == _XT and ":" in v:
                p, local = v.split(":", 1)
                v = "{%s}%s" % (ns.get(p, p), local)
            out[k] = v
        return out

    def walk(x, y, path):
        if len(diffs) >= limit:
            return
        if x.tag != y.tag:
            diffs.append(f"{path}: tag {x.tag} != {y.tag}")
            return
        ax, ay = norm_attrs(x, na), norm_attrs(y, nb)
        if ax != ay:
            keys = sorted(set(ax) | set(ay))
            for k in keys:
                if ax.get(k) != ay.get(k):
                    diffs.append(f"{path}@{k}: {ax.get(k)!r} != {ay.get(k)!r}")
        tx, ty = (x.text or "").strip(), (y.text or "").strip()
        if tx != ty:
            diffs.append(f"{path}: text {tx!r} != {ty!r}")
        cx = [c for c in x if isinstance(c.tag, str)]
        cy = [c for c in y if isinstance(c.tag, str)]
        if len(cx) != len(cy):
            diffs.append(f"{path}: child count {len(cx)} != {len(cy)}")
        for i, (c1, c2) in enumerate(zip(cx, cy)):
            ident = c1.get("{%s}id" % XMI_NS) or i
            walk(c1, c2, f"{path}/{c1.tag}[{ident}]")

    walk(ra, rb, ra.tag)
    return diffs
