"""FastAPI application: REST API + static UI (fully offline)."""
from __future__ import annotations

import json
import re
import threading
import time
from importlib import resources
from pathlib import Path
from typing import Any

from fastapi import APIRouter, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

from .. import __version__
from ..ai import AIService, OllamaError
from ..ai.pipeline import convert
from ..config import Settings
from ..exporter import MODES, export_project, report_html
from ..metamodel import metamodel
from ..rules import RULES
from ..rules.guidance import CCB_TYPES
from ..rules.query import check_query
from ..scaffold import Planner, measurement_candidates, slice_view
from ..sdm import SdmLibrary, tokens
from ..store import CommandError, Project, ProjectManager
from . import views
from .static import UIStaticFiles, build_id, render_index


# ------------------------------------------------------------------------------------------------
# request bodies
# ------------------------------------------------------------------------------------------------

class NewProject(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    kind: str = "DSDM"
    sdm: str | None = None
    description: str = ""


class PatchProject(BaseModel):
    title: str | None = None
    kind: str | None = None
    scope: str | None = None
    rules: dict[str, bool] | None = None
    description: str | None = None


class Commands(BaseModel):
    label: str = ""
    commands: list[dict[str, Any]]


class ScaffoldReq(BaseModel):
    action: str  # logical | platform | chain | measurement | platformType | char | retype
    entity: str | None = None
    empty: bool = False
    realizes: str | None = None
    typeId: str | None = None
    rolename: str | None = None
    lower: int | None = None
    upper: int | None = None
    precision: str | None = None
    char: str | None = None
    regenerate: bool = True
    choices: dict[str, Any] = {}
    recursive: bool = True
    preview: bool = False
    observable: str | None = None
    measurementSystem: str | None = None
    measurement: str | None = None
    name: str | None = None
    description: str = ""
    vtuOverrides: dict[str, Any] = {}
    constraints: list[str] = []


class NoteReq(BaseModel):
    kind: str = "downselect"
    id: str
    value: Any = None


class LayoutReq(BaseModel):
    level: str
    positions: dict[str, dict[str, float]]


class QueryReq(BaseModel):
    spec: str
    level: str = "conceptual"


class ProposeReq(BaseModel):
    description: str = Field(min_length=1, max_length=20000)
    model: str | None = None
    focus: str | None = None  # existing conceptual Entity whose Characteristics are drafted


class ApplyProposalReq(BaseModel):
    proposal: dict[str, Any]
    includeLogical: bool = False
    includePlatform: bool = False
    focus: str | None = None


class DescribeReq(BaseModel):
    element: str
    model: str | None = None


# ------------------------------------------------------------------------------------------------

def _err(e: CommandError, status: int = 400):
    raise HTTPException(status_code=status, detail={"ko": e.ko, "en": e.en, "index": e.index})


def _ollama_err(e: OllamaError):
    raise HTTPException(status_code=503, detail={"ko": e.ko, "en": e.en})


def create_app(home: Path | None = None, ai_client_factory=None) -> FastAPI:
    settings = Settings(home)
    home = settings.home
    library = SdmLibrary(home)
    projects = ProjectManager(home, library)
    ai = AIService(settings, home, ai_client_factory)
    mm = metamodel()

    app = FastAPI(title="FACE Data Modeler", version=__version__, docs_url="/api/docs", redoc_url=None,
                  openapi_url="/api/openapi.json")
    app.state.settings = settings
    app.state.projects = projects
    app.state.library = library
    app.state.ai = ai
    api = APIRouter(prefix="/api")

    def proj(pid: str) -> Project:
        try:
            return projects.open(pid)
        except KeyError:
            raise HTTPException(status_code=404, detail={"ko": "프로젝트를 찾을 수 없습니다.", "en": "Project not found."})

    def element(p: Project, eid: str):
        el = p.ws.get(eid)
        if el is None:
            raise HTTPException(status_code=404, detail={"ko": "요소를 찾을 수 없습니다.", "en": "Element not found."})
        return el

    def after_change(p: Project, extra: dict | None = None) -> dict:
        val = p.validation(settings.rule_settings())
        out = {"ok": True, "version": p.model.version, "counts": val["counts"], "history": p.history.state()}
        out.update(extra or {})
        return out

    # --- meta / settings ------------------------------------------------------------------------
    @api.get("/health")
    def health():
        return {"ok": True, "version": __version__, "home": str(home), "ui": ui_build}

    @api.get("/meta")
    def meta():
        return {"classes": [c.to_dict() for c in mm.classes.values()],
                "rules": [r.to_dict() for r in RULES], "ccbTypes": sorted(CCB_TYPES), "exportModes": list(MODES)}

    @api.get("/settings")
    def get_settings():
        return settings.values

    @api.put("/settings")
    def put_settings(patch: dict[str, Any]):
        allowed = {"language", "ollama", "rules", "precision.real", "precision.integer", "autoIdentifier",
                   "ai.descriptionLanguage", "theme"}
        bad = [k for k in patch if k not in allowed]
        if bad:
            raise HTTPException(400, detail={"ko": f"변경할 수 없는 설정: {bad}", "en": f"Not editable: {bad}"})
        return settings.update(patch)

    # --- SDM ----------------------------------------------------------------------------------------
    @api.get("/sdm")
    def sdm_list():
        library.discover()
        return library.list()

    def sdm_entry(name: str):
        e = library.get(name)
        if e is None:
            raise HTTPException(404, detail={"ko": "SDM을 찾을 수 없습니다.", "en": "SDM not found."})
        e.load()
        return e

    @api.get("/sdm/{name}/children")
    def sdm_children(name: str, parent: str | None = None):
        e = sdm_entry(name)
        m = e.model
        node = m.get(parent) if parent else m.data_models()[0]
        if node is None:
            raise HTTPException(404, detail={"ko": "node 없음", "en": "Node not found"})
        return [views.tree_node(None, c, 0) | {"sdm": True} for c in node.children()]  # type: ignore[arg-type]

    @api.get("/sdm/{name}/search")
    def sdm_search(name: str, q: str = "", types: str = "", limit: int = 50):
        e = sdm_entry(name)
        tset = {t for t in types.split(",") if t}
        res = []
        ql = q.lower().strip()
        hits = e.search_index.search(tokens(q), 400) if q.strip() else []
        exact = [el for el in e.model.elements() if ql and el.meta.is_element and el.name.lower() == ql]
        seen = set()
        for el in exact + [e.model.get(i) for i, _ in hits]:
            if el is None or el.id in seen:
                continue
            if tset and not any(el.is_kind(t) for t in tset):
                continue
            seen.add(el.id)
            res.append({"id": el.id, "name": el.name, "type": el.type, "metatype": el.meta.name,
                        "description": el.description[:200], "path": el.path_label(),
                        "deprecated": el.description.lstrip().upper().startswith("[DEPRECATED]")})
            if len(res) >= limit:
                break
        return res

    # --- projects -----------------------------------------------------------------------------------
    @api.get("/projects")
    def list_projects():
        return projects.list()

    @api.post("/projects")
    def create_project(body: NewProject):
        p = projects.create(body.title, body.kind, body.sdm, body.description)
        return p.summary()

    @api.post("/projects/import")
    async def import_project(file: UploadFile = File(...), title: str = Form(""), sdm: str = Form(""),
                             kind: str = Form("USM")):
        limit = int(settings.get("upload_limit_mb", 64)) * 1024 * 1024
        data = await file.read()
        if len(data) > limit:
            raise HTTPException(413, detail={"ko": "파일이 너무 큽니다.", "en": "File too large."})
        try:
            p, rep = projects.import_face(data, title or Path(file.filename or "import").stem, sdm or None, kind)
        except CommandError as e:
            _err(e)
        except ValueError as e:
            raise HTTPException(400, detail={"ko": f"가져오기 실패: {e}", "en": f"Import failed: {e}"})
        return {"project": p.summary(), "report": rep}

    @api.get("/projects/{pid}")
    def get_project(pid: str):
        return proj(pid).summary()

    @api.patch("/projects/{pid}")
    def patch_project(pid: str, body: PatchProject):
        p = proj(pid)
        for k in ("title", "kind", "scope", "description"):
            v = getattr(body, k)
            if v is not None:
                p.meta[k] = v
        if body.rules is not None:
            p.meta.setdefault("rules", {}).update(body.rules)
        p._val_cache = None
        p.save_meta()
        return p.summary()

    @api.delete("/projects/{pid}")
    def delete_project(pid: str):
        try:
            projects.delete(pid)
        except KeyError:
            raise HTTPException(404, detail={"ko": "프로젝트 없음", "en": "Not found"})
        return {"ok": True}

    @api.get("/projects/{pid}/tree")
    def tree(pid: str):
        p = proj(pid)
        return {"root": views.tree_node(p.ws, p.data_model()), "version": p.model.version,
                "packages": {lvl: p.package(lvl).id for lvl in ("conceptual", "logical", "platform")}}

    @api.get("/projects/{pid}/elements/{eid}")
    def get_element(pid: str, eid: str):
        p = proj(pid)
        el = element(p, eid)
        val = p.validation(settings.rule_settings())
        d = views.element_detail(p.ws, el, val["problems"])
        d["down"] = p.meta.get("notes", {}).get("downselect", {}).get(eid)
        return d

    def _cands(p: Project, feature: str, element: str | None, type: str | None, parent: str | None,
               q: str, limit: int, realizes: str | None):
        el = p.ws.get(element) if element else None
        if el is None and not type:
            raise HTTPException(400, detail={"ko": "element 또는 type이 필요합니다.", "en": "element or type required"})
        t = el.type if el is not None else type
        if t not in mm.classes or feature not in mm.get(t).features:
            raise HTTPException(400, detail={"ko": "잘못된 feature", "en": "Invalid feature"})
        return views.candidates(p.ws, feature, el, t, p.ws.get(parent) if parent else None, q, limit,
                                p.ws.get(realizes) if realizes else None)

    @api.get("/projects/{pid}/candidates")
    def get_candidates(pid: str, feature: str, element: str | None = None, type: str | None = None,
                       parent: str | None = None, q: str = "", limit: int = 300, realizes: str | None = None):
        return _cands(proj(pid), feature, element, type, parent, q, limit, realizes)

    @api.get("/projects/{pid}/candidate-tree")
    def get_candidate_tree(pid: str, feature: str, element: str | None = None, type: str | None = None,
                           parent: str | None = None, q: str = "", realizes: str | None = None):
        """Candidates placed in their package hierarchy; Measurements carry their axis/VTU summary."""
        p = proj(pid)
        items = _cands(p, feature, element, type, parent, q, 5000, realizes)
        if len(items) <= 400:
            from ..scaffold import describe_measurement
            for it in items:
                if it["type"] == "logical.Measurement":
                    it["detail"] = describe_measurement(p.ws, p.ws.get(it["id"]))
        sdm_label = "SDM " + (p.meta.get("sdm") or "").replace("FACE_3.1_Shared_Data_Model_", "").removesuffix(".xml").removesuffix(".face")
        return views.candidate_tree(p.ws, items, p.meta.get("title") or p.model.root.label(), sdm_label)

    @api.post("/projects/{pid}/commands")
    def post_commands(pid: str, body: Commands):
        p = proj(pid)
        try:
            res = p.execute(body.label, body.commands)
        except CommandError as e:
            _err(e)
        return after_change(p, {"mapping": res.mapping, "created": res.created})

    @api.post("/projects/{pid}/undo")
    def undo(pid: str):
        p = proj(pid)
        return after_change(p, {"label": p.undo()})

    @api.post("/projects/{pid}/redo")
    def redo(pid: str):
        p = proj(pid)
        return after_change(p, {"label": p.redo()})

    @api.get("/projects/{pid}/validation")
    def validation(pid: str):
        p = proj(pid)
        return p.validation(settings.rule_settings())

    @api.get("/projects/{pid}/impact/{eid}")
    def impact(pid: str, eid: str):
        p = proj(pid)
        el = element(p, eid)
        ids = {e.id for e in el.iter()}
        out = []
        for i in ids:
            for r in p.ws.referrers(i):
                if r.id not in ids:
                    out.append(views.short(p.ws, r) | {"target": i})
        return {"element": views.short(p.ws, el), "descendants": len(ids) - 1, "referrers": out}

    @api.get("/projects/{pid}/cascade/{eid}")
    def cascade(pid: str, eid: str):
        """What deleting ``eid`` affects: elements that (transitively) realize it, which can be deleted
        with it, and other references that will simply be removed."""
        p = proj(pid)
        el = element(p, eid)
        realizers, seen, queue = [], {el.id}, [el.id]
        while queue:
            cur = queue.pop(0)
            for r in p.ws.realized_by(cur):
                if r.id in seen or p.ws.is_sdm(r):
                    continue
                seen.add(r.id)
                queue.append(r.id)
                owner = r.parent.label() if r.parent is not None and r.parent.meta.is_element else None
                realizers.append(views.short(p.ws, r) | {"realizes": cur, "owner": owner, "level": r.meta.level})

        def gone(ids: set[str]) -> set[str]:
            out = set()
            for i in ids:
                e = p.ws.get(i)
                if e is not None:
                    out |= {x.id for x in e.iter()}
            return out

        all_gone = gone(seen)
        refs = []
        for i in gone({el.id}):
            for r in p.ws.referrers(i):
                if r.id not in all_gone and not any(r.id == x["id"] for x in refs):
                    refs.append(views.short(p.ws, r) | {"target": i})
        # delete order: deepest realizer first, skipping anything already inside another deleted element
        tops = [x["id"] for x in realizers]
        inside = set()
        for i in tops:
            e = p.ws.get(i)
            inside |= {x.id for x in e.iter() if x.id != i}
        order = [i for i in reversed(tops) if i not in inside]
        owner = el.parent.label() if el.parent is not None and el.parent.meta.is_element else None
        return {"element": views.short(p.ws, el) | {"owner": owner, "level": el.meta.level},
                "realizers": realizers, "referrers": refs,
                "only": [{"op": "delete", "id": el.id}],
                "cascade": [{"op": "delete", "id": i} for i in order] + [{"op": "delete", "id": el.id}]}

    @api.get("/projects/{pid}/slice/{eid}")
    def get_slice(pid: str, eid: str):
        p = proj(pid)
        return slice_view(p.ws, element(p, eid), p.meta.get("notes"))

    @api.get("/projects/{pid}/measurements")
    def measurements(pid: str, observable: str, hint: str = ""):
        p = proj(pid)
        return measurement_candidates(p.ws, observable, hint)

    @api.post("/projects/{pid}/scaffold")
    def scaffold(pid: str, body: ScaffoldReq):
        p = proj(pid)
        pk = {lvl: p.package(lvl).id for lvl in ("conceptual", "logical", "platform")}
        rs = {**settings.rule_settings(), "precision.integer": settings.get("precision.integer", 1)}
        pl = Planner(p.ws, pk, rs, p.meta.get("notes"))
        label = "스캐폴딩"
        result_tmp = None
        if body.action in ("logical", "platform", "chain"):
            el = element(p, body.entity or "")
            if body.action in ("logical", "chain"):
                if el.level != "conceptual":
                    raise HTTPException(400, detail={"ko": "Conceptual Entity를 선택하세요.", "en": "Select a conceptual Entity."})
                result_tmp = pl.logical_entity(el, body.choices, body.recursive, empty=body.empty)
                label = f"'{el.name}' LDM realization 생성"
            else:
                if el.level != "logical":
                    raise HTTPException(400, detail={"ko": "Logical Entity를 선택하세요.", "en": "Select a logical Entity."})
                result_tmp = pl.platform_entity(el, body.choices, body.recursive, empty=body.empty)
                label = f"'{el.name}' PDM realization 생성"
        elif body.action == "char":
            owner, rz = element(p, body.entity or ""), element(p, body.realizes or "")
            if owner.meta.level not in ("logical", "platform") or not owner.is_kind(f"{owner.meta.level}.Entity"):
                raise HTTPException(400, detail={"ko": "Logical/Platform Entity가 필요합니다.", "en": "Logical/platform Entity required."})
            result_tmp = pl.characteristic(owner, rz, body.typeId, body.rolename, body.lower, body.upper,
                                           body.precision)
            label = f"Characteristic '{body.rolename or rz.attrs.get('rolename', '')}' 추가"
        elif body.action == "retype":
            ch = element(p, body.char or "")
            element(p, body.typeId or "")
            pl.retype(ch, body.typeId or "", body.regenerate)
            label = f"'{ch.label()}' type 변경"
        elif body.action == "measurement":
            obs, ms = element(p, body.observable or ""), element(p, body.measurementSystem or "")
            result_tmp = pl.measurement(obs, ms, body.name or f"{obs.name}_Meas", body.description,
                                        body.vtuOverrides, body.constraints)
            label = f"Measurement '{body.name}' 생성"
        elif body.action == "platformType":
            result_tmp = pl.platform_type(element(p, body.measurement or ""))
            label = "PlatformDataType 생성"
        else:
            raise HTTPException(400, detail={"ko": "알 수 없는 action", "en": "Unknown action"})
        plan = pl.plan.to_dict()
        if body.preview:
            return {"plan": plan}
        try:
            res = p.execute(label, plan["commands"]) if plan["commands"] else None
        except CommandError as e:
            _err(e)
        mapping = res.mapping if res else {}
        if body.action == "chain" and res is not None:
            # second step: platform realization of the logical entity just created
            lid = mapping.get(plan["created"].get(body.entity or ""), None)
            if lid is None:
                lid = next((e.id for e in p.ws.realized_by(body.entity or "") if e.is_kind("logical.Entity")), None)
            if lid:
                pl2 = Planner(p.ws, pk, rs, p.meta.get("notes"))
                pl2.platform_entity(p.ws.get(lid), {}, body.recursive)
                plan2 = pl2.plan.to_dict()
                if plan2["commands"]:
                    try:
                        r2 = p.execute(label.replace("LDM", "PDM"), plan2["commands"])
                        mapping.update(r2.mapping)
                    except CommandError as e:
                        _err(e)
                plan["warnings"] += plan2["warnings"]
        created = {src: mapping.get(t, t) for src, t in plan["created"].items()}
        return after_change(p, {"mapping": mapping, "warnings": plan["warnings"], "createdFor": created,
                                "commandCount": len(plan["commands"]),
                                "result": mapping.get(result_tmp, result_tmp) if result_tmp else None})

    @api.get("/projects/{pid}/path-options")
    def path_options(pid: str, entity: str):
        p = proj(pid)
        ent = element(p, entity)
        from ..rules.helpers import all_chars, get_rolename, get_type
        fwd = []
        for c in all_chars(p.ws, ent):
            tt = get_type(p.ws, c)
            fwd.append({"id": c.id, "kind": "CharacteristicPathNode", "label": get_rolename(p.ws, c) or c.label(),
                        "metatype": c.meta.name, "next": views.short(p.ws, tt) if tt is not None and
                        tt.type.endswith(("Entity", "Association")) else None,
                        "typeName": tt.label() if tt is not None else None})
        back = []
        for part in p.ws.of_kind(f"{ent.meta.level}.Participant"):
            if part.ref("type") == ent.id and part.parent is not None:
                back.append({"id": part.id, "kind": "ParticipantPathNode",
                             "label": f"{part.parent.label()}.{get_rolename(p.ws, part) or ''}",
                             "next": views.short(p.ws, part.parent)})
        return {"entity": views.short(p.ws, ent), "forward": fwd, "backward": back}

    @api.post("/projects/{pid}/notes")
    def notes(pid: str, body: NoteReq):
        p = proj(pid)
        p.set_note(body.kind, body.id, body.value)
        return after_change(p, {"notes": p.meta.get("notes")})

    @api.put("/projects/{pid}/layout")
    def layout(pid: str, body: LayoutReq):
        p = proj(pid)
        p.meta.setdefault("layout", {}).setdefault(body.level, {}).update(body.positions)
        p.save_meta()
        return {"ok": True}

    @api.get("/projects/{pid}/diagram")
    def get_diagram(pid: str, level: str = "conceptual"):
        p = proj(pid)
        if level not in ("conceptual", "logical", "platform"):
            raise HTTPException(400, detail={"ko": "level 오류", "en": "bad level"})
        return views.diagram(p.ws, level, p.meta.get("layout", {}).get(level, {}))

    @api.get("/projects/{pid}/connect-options")
    def connect_options(pid: str, source: str, target: str):
        """What a drag from ``source`` to ``target`` in the diagram can create at that level."""
        p = proj(pid)
        return views.connect_options(p.ws, element(p, source), element(p, target))

    @api.get("/projects/{pid}/ccb")
    def ccb(pid: str):
        p = proj(pid)
        return [views.short(p.ws, e) | {"description": e.description}
                for e in p.model.elements() if e.type in CCB_TYPES]

    @api.post("/projects/{pid}/query/check")
    def query_check(pid: str, body: QueryReq):
        p = proj(pid)
        return {"problems": check_query(p.ws, body.spec, body.level)}

    # --- export -------------------------------------------------------------------------------------
    def _mode(mode: str) -> str:
        if mode not in MODES:
            raise HTTPException(400, detail={"ko": "mode는 closure|full|user", "en": "mode must be closure|full|user"})
        return mode

    @api.get("/projects/{pid}/export/report")
    def export_report(pid: str, mode: str = "closure"):
        p = proj(pid)
        _, rep = export_project(p.ws, p.rule_settings(settings.rule_settings()), p.meta.get("notes"), _mode(mode))
        return rep

    def _disposition(p: Project, suffix: str) -> str:
        """Download name from the project title (Korean allowed, RFC 6266/5987) with an ASCII fallback."""
        from urllib.parse import quote
        title = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", (p.meta.get("title") or p.meta["name"])).strip(" .") or p.meta["name"]
        return f"attachment; filename=\"{p.meta['name']}{suffix}\"; filename*=UTF-8''{quote(title + suffix)}"

    @api.get("/projects/{pid}/export/report.html")
    def export_report_html(pid: str, mode: str = "closure"):
        p = proj(pid)
        _, rep = export_project(p.ws, p.rule_settings(settings.rule_settings()), p.meta.get("notes"), _mode(mode))
        return HTMLResponse(report_html(rep, p.meta.get("title", p.meta["name"])),
                            headers={"Content-Disposition": _disposition(p, "_export_report.html")})

    @api.get("/projects/{pid}/export/file")
    def export_file(pid: str, mode: str = "closure", force: bool = False):
        p = proj(pid)
        data, rep = export_project(p.ws, p.rule_settings(settings.rule_settings()), p.meta.get("notes"), _mode(mode))
        if rep["counts"].get("error", 0) and not force:
            raise HTTPException(409, detail={"ko": f"오류 {rep['counts']['error']}건이 있어 export할 수 없습니다. "
                                                   "강제로 내보내려면 force를 사용하세요.",
                                             "en": "Model has errors; use force=true to export anyway.",
                                             "counts": rep["counts"]})
        suffix = {"closure": "", "full": "_fullSDM", "user": "_userOnly"}[mode]
        return Response(data, media_type="application/xml",
                        headers={"Content-Disposition": _disposition(p, f"{suffix}.face"),
                                 "X-Export-Errors": str(rep["counts"].get("error", 0))})

    # --- AI -------------------------------------------------------------------------------------------
    @api.get("/ai/status")
    def ai_status():
        return ai.status()

    def sse(gen):
        return StreamingResponse(gen, media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    def _event(obj: dict) -> str:
        return "data: " + json.dumps(obj, ensure_ascii=False) + "\n\n"

    def _run_streaming(work):
        """Run ``work(emit, cancel)`` in a thread and stream its events as SSE."""
        import queue
        q: "queue.Queue[dict | None]" = queue.Queue()
        cancel = threading.Event()

        def emit(ev: dict):
            q.put(ev)

        def runner():
            try:
                result = work(emit, cancel)
                q.put({"type": "result", "data": result})
            except OllamaError as e:
                q.put({"type": "error", "message": {"ko": e.ko, "en": e.en}})
            except CommandError as e:
                q.put({"type": "error", "message": {"ko": e.ko, "en": e.en}})
            except Exception as e:  # pragma: no cover - surfaced to UI
                q.put({"type": "error", "message": {"ko": f"내부 오류: {e}", "en": f"Internal error: {e}"}})
            finally:
                q.put(None)

        threading.Thread(target=runner, daemon=True).start()

        def gen():
            try:
                while True:
                    try:
                        ev = q.get(timeout=15)
                    except Exception:
                        yield ": keep-alive\n\n"
                        continue
                    if ev is None:
                        break
                    yield _event(ev)
            finally:
                cancel.set()
        return sse(gen())

    @api.post("/projects/{pid}/ai/propose")
    def ai_propose(pid: str, body: ProposeReq):
        p = proj(pid)
        pkg = p.package("conceptual").id

        def work(emit, cancel):
            return ai.propose(p.ws, pkg, body.description, p.rule_settings(settings.rule_settings()),
                              p.meta.get("notes", {}), body.model, emit, cancel, body.focus)
        return _run_streaming(work)

    @api.post("/projects/{pid}/ai/apply")
    def ai_apply(pid: str, body: ApplyProposalReq):
        p = proj(pid)
        conv = convert(p.ws, body.proposal, p.package("conceptual").id,
                       {**settings.rule_settings(), "autoIdentifier": settings.get("autoIdentifier", True),
                        "ai.descriptionLanguage": settings.get("ai.descriptionLanguage", "en")}, body.focus)
        if not conv["commands"]:
            raise HTTPException(400, detail={"ko": "적용할 항목이 없습니다.", "en": "Nothing to apply."})
        try:
            res = p.execute("AI 제안 적용", conv["commands"])
        except CommandError as e:
            _err(e)
        created = [res.mapping[it["tmp"]] for it in conv["items"] if it.get("tmp") in res.mapping]
        # Entities to realize: the new ones and an extended target (its LDM/PDM are completed, not duplicated)
        targets = created + [it["exists"] for it in conv["items"]
                             if it.get("extend") and it.get("accepted", True) and it["exists"] not in created]
        warnings: list[dict] = []
        if body.includeLogical and targets:
            pk = {lvl: p.package(lvl).id for lvl in ("conceptual", "logical", "platform")}
            rs = {**settings.rule_settings(), "precision.integer": settings.get("precision.integer", 1)}
            pl = Planner(p.ws, pk, rs, p.meta.get("notes"))
            for eid in targets:
                pl.logical_entity(p.ws.get(eid), {}, True)
            warnings += pl.plan.warnings
            if pl.plan.commands:
                p.execute("AI: LDM realization", pl.plan.commands)
            if body.includePlatform:
                pl2 = Planner(p.ws, pk, rs, p.meta.get("notes"))
                for eid in targets:
                    for le in p.ws.realized_by(eid):
                        if le.is_kind("logical.Entity") and not p.ws.is_sdm(le):
                            pl2.platform_entity(le, {}, True)
                warnings += pl2.plan.warnings
                if pl2.plan.commands:
                    p.execute("AI: PDM realization", pl2.plan.commands)
        return after_change(p, {"created": created, "targets": targets, "warnings": warnings})

    @api.post("/projects/{pid}/ai/describe")
    def ai_describe(pid: str, body: DescribeReq):
        p = proj(pid)
        try:
            return ai.describe(p.ws, element(p, body.element), body.model)
        except OllamaError as e:
            _ollama_err(e)

    app.include_router(api)

    # --- static UI ----------------------------------------------------------------------------------------
    # Served under /ui/<content hash>/ with a fixed MIME table (see api/static.py: Windows registry
    # often maps .js to text/plain, which makes browsers refuse ES modules -> blank page).
    static_dir = Path(str(resources.files("facemodeler").joinpath("static")))
    ui_build = build_id(static_dir)
    app.mount(f"/ui/{ui_build}", UIStaticFiles(directory=str(static_dir)), name="ui")
    app.mount("/static", UIStaticFiles(directory=str(static_dir)), name="static")

    @app.get("/")
    def index():
        return HTMLResponse(render_index(static_dir, ui_build),
                            headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})

    @app.middleware("http")
    async def no_cache_api(request: Request, call_next):
        t0 = time.perf_counter()
        resp = await call_next(request)
        resp.headers["X-Response-Time-ms"] = f"{(time.perf_counter() - t0) * 1000:.1f}"
        return resp

    @app.exception_handler(CommandError)
    async def cmd_err(request: Request, exc: CommandError):
        return JSONResponse(status_code=400, content={"detail": exc.to_dict()})

    return app
