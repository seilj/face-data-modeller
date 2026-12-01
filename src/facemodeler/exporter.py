"""Export of a project to a single conformant .face file.

Modes
-----
* ``closure`` (default): user model + every SDM element it (transitively) references, copied
  with original xmi:id/name/description inside the original SDM package path.
* ``full``: user model + the complete SDM.
* ``user``: user model only (internal review; NOT for conformance submission – references to
  the SDM are unresolved in the file).
"""
from __future__ import annotations

import html
import json
import time

from .model import Element, Model, Raw, clone_element
from .model.workspace import Workspace
from .rules import validate
from .xmi import read_face, write_face

MODES = ("closure", "full", "user")


def _top_owner(el: Element) -> Element:
    """The packaged element owning ``el`` (direct child of a ConceptualDataModel/LDM/PDM)."""
    cur = el
    while cur.parent is not None and not cur.parent.type.startswith("datamodel."):
        cur = cur.parent
    return cur


def sdm_closure(ws: Workspace) -> set[str]:
    """Ids of SDM top-level elements needed by the user model (transitive)."""
    if ws.sdm is None:
        return set()
    needed: set[str] = set()
    stack: list[Element] = list(ws.user.elements())
    visited: set[str] = set()
    while stack:
        el = stack.pop()
        for fname, f in el.meta.features.items():
            if not f.is_reference:
                continue
            for t in el.refs(fname):
                tgt = ws.sdm.index.get(t)
                if tgt is None or t in ws.user.index:
                    continue
                top = _top_owner(tgt)
                if top.id in visited:
                    continue
                visited.add(top.id)
                needed.add(top.id)
                stack.extend(top.iter())
    return needed


def _prune_copy(pkg: Element, keep: set[str]) -> Element | None:
    """Copy of an SDM package keeping only packaged elements in ``keep`` (whole subtrees)."""
    out = Element(pkg.id, pkg.type, dict(pkg.attrs))
    out.feature = pkg.feature
    for c in pkg.contents:
        if isinstance(c, Raw):
            continue
        if c.type.startswith("datamodel."):
            sub = _prune_copy(c, keep)
            if sub is not None:
                sub.parent = out
                out.contents.append(sub)
        elif c.id in keep:
            cc = clone_element(c)
            cc.parent = out
            out.contents.append(cc)
    return out if out.contents else None


def build_export_model(ws: Workspace, mode: str = "closure") -> tuple[Model, dict]:
    if mode not in MODES:
        raise ValueError(mode)
    root = clone_element(ws.user.root)
    model = Model(root, ws.user.nsmap)
    stats = {"mode": mode, "userElements": len(ws.user.index), "sdmElements": 0, "sdmTopLevel": 0}
    if ws.sdm is not None and mode != "user":
        dm = model.data_models()[0]
        sdm_dm = ws.sdm.data_models()[0]
        keep = sdm_closure(ws) if mode == "closure" else None
        for pkg in sdm_dm.children():
            if not pkg.type.startswith("datamodel."):
                continue
            if keep is None:
                cp = clone_element(pkg)
            else:
                cp = _prune_copy(pkg, keep)
            if cp is None:
                continue
            cp.parent = dm
            cp.feature = pkg.feature
            dm.contents.append(cp)
        model.reindex()
        stats["sdmTopLevel"] = len(keep) if keep is not None else None
        stats["sdmElements"] = len(model.index) - len(ws.user.index)
        for p, u in ws.sdm.nsmap.items():
            model.nsmap.setdefault(p, u)
    return model, stats


def export_project(ws: Workspace, settings: dict, notes: dict, mode: str = "closure") -> tuple[bytes, dict]:
    t0 = time.perf_counter()
    model, stats = build_export_model(ws, mode)
    data = write_face(model)
    # self-check: re-read the exported bytes and confirm every reference resolves inside the file
    re_model, _ = read_face(data)
    dangling = []
    for el in re_model.elements():
        for fname, f in el.meta.features.items():
            if f.is_reference:
                for t in el.refs(fname):
                    if t not in re_model.index:
                        dangling.append({"element": el.id, "name": el.label(), "feature": fname, "target": t})
    val = validate(ws, settings, notes)
    report = {
        "generated": time.strftime("%Y-%m-%dT%H:%M:%S"), "stats": stats, "bytes": len(data),
        "counts": val["counts"], "problems": val["problems"],
        "danglingReferences": dangling[:200], "danglingCount": len(dangling),
        "selfContained": not dangling, "ms": round((time.perf_counter() - t0) * 1000, 1),
        "conformanceNote": {
            "ko": "UDDL/OCL 검증은 이 도구 기준입니다. 공식 적합성은 FACE CTS와 SDM Governance Plan으로 확인하세요.",
            "en": "Validation reflects this tool's rule set; official conformance requires the FACE CTS."},
    }
    if mode == "user":
        report["warning"] = {"ko": "'모델만' 내보내기는 SDM 참조가 파일 밖을 가리켜 적합성 제출용이 아닙니다.",
                             "en": "'User only' export has unresolved SDM references; not for conformance."}
    return data, report


def report_html(report: dict, title: str) -> str:
    rows = "".join(
        f"<tr class='{html.escape(p['severity'])}'><td>{html.escape(p['severity'])}</td><td>{html.escape(p['code'])}</td>"
        f"<td>{html.escape(p['elementPath'])}</td><td>{html.escape(p['message']['ko'])}</td>"
        f"<td>{html.escape(p['source'])}</td></tr>" for p in report["problems"])
    c = report["counts"]
    st = report["stats"]
    return f"""<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><title>Export report – {html.escape(title)}</title>
<style>body{{font-family:system-ui,sans-serif;margin:24px;color:#1b1f24}}table{{border-collapse:collapse;width:100%;font-size:13px}}
td,th{{border:1px solid #d8dde3;padding:6px 8px;text-align:left;vertical-align:top}}th{{background:#f3f5f7}}
.error td:first-child{{color:#b42318;font-weight:600}}.warning td:first-child{{color:#b54708}}.info td:first-child{{color:#175cd3}}
.kpi{{display:flex;gap:16px;margin:12px 0}}.kpi div{{border:1px solid #d8dde3;border-radius:8px;padding:10px 14px}}</style></head>
<body><h1>Export report — {html.escape(title)}</h1><p>{html.escape(report['generated'])} · mode <b>{html.escape(st['mode'])}</b>
 · {report['bytes']:,} bytes · self-contained: <b>{'yes' if report['selfContained'] else 'NO'}</b></p>
<div class="kpi"><div>errors <b>{c.get('error', 0)}</b></div><div>warnings <b>{c.get('warning', 0)}</b></div>
<div>info <b>{c.get('info', 0)}</b></div><div>user elements <b>{st['userElements']}</b></div><div>SDM elements <b>{st['sdmElements']}</b></div></div>
<p>{html.escape(report['conformanceNote']['ko'])}</p>
<table><tr><th>심각도</th><th>규칙</th><th>요소</th><th>내용</th><th>근거</th></tr>{rows}</table>
<script type="application/json" id="data">{html.escape(json.dumps({k: v for k, v in report.items() if k != 'problems'}, ensure_ascii=False))}</script>
</body></html>"""
