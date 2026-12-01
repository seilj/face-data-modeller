"""Projects: one folder per project with ``model.face`` (the user model, saved after every
transaction – atomic write + .bak) and ``project.json`` (title, SDM, notes, layout, scope)."""
from __future__ import annotations

import json
import re
import shutil
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from ..metamodel.meta import NS_BY_PREFIX
from ..model import Element, Model, new_id
from ..model.workspace import Workspace
from ..rules import validate
from ..sdm import SdmLibrary
from ..xmi import read_face, write_face
from .commands import ApplyResult, CommandError, History, apply_commands

_SLUG = re.compile(r"[^a-zA-Z0-9_-]+")


def to_identifier(title: str, fallback: str = "Model") -> str:
    s = re.sub(r"[^_a-zA-Z0-9]", "_", title or "")
    s = re.sub(r"_+", "_", s).strip("_")
    if not s or not s[0].isalpha():
        s = fallback + ("_" + s if s else "")
    return s


def new_architecture_model(name: str, description: str = "") -> Model:
    root = Element(new_id(), "face.ArchitectureModel", {"xmi:version": "2.0", "name": name, "description": description})
    dm = Element(new_id(), "datamodel.DataModel", {"name": name, "description": description})
    dm.parent, dm.feature = root, "dm"
    root.contents.append(dm)
    for feat, typ, suffix in (("cdm", "datamodel.ConceptualDataModel", "Conceptual"),
                              ("ldm", "datamodel.LogicalDataModel", "Logical"),
                              ("pdm", "datamodel.PlatformDataModel", "Platform")):
        pkg = Element(new_id(), typ, {"name": f"{name}_{suffix}", "description": ""})
        pkg.parent, pkg.feature = dm, feat
        dm.contents.append(pkg)
    ns = {"xmi": NS_BY_PREFIX["xmi"], "face": NS_BY_PREFIX["face"], "datamodel": NS_BY_PREFIX["datamodel"],
          "conceptual": NS_BY_PREFIX["conceptual"], "logical": NS_BY_PREFIX["logical"],
          "platform": NS_BY_PREFIX["platform"]}
    return Model(root, ns)


def strip_sdm_content(model: Model, sdm: Model) -> int:
    """Remove SDM elements (same xmi:id as the library) from an imported model so the project
    references the read-only library instead of carrying a copy. Returns removed count."""
    removed = 0
    for dm in model.data_models():
        for pkg in list(dm.children()):
            removed += _strip(model, pkg, sdm)
    return removed


def _strip(model: Model, el: Element, sdm: Model) -> int:
    is_package = el.type.startswith("datamodel.")
    if el.id in sdm.index and not is_package:
        model.remove(el)
        return 1
    n = 0
    for c in list(el.children()):
        n += _strip(model, c, sdm)
    if el.id in sdm.index and is_package:
        if not el.children() and not el.raws():
            model.remove(el)
        else:  # user content kept inside an SDM package: give the package its own id
            model.index.pop(el.id, None)
            el.id = new_id()
            model.index[el.id] = el
    return n


class Project:
    def __init__(self, pdir: Path, meta: dict, model: Model, library: SdmLibrary):
        self.dir = pdir
        self.meta = meta
        self.model = model
        self.library = library
        self.history = History()
        self.lock = threading.RLock()
        entry = library.get(meta.get("sdm"))
        self.sdm_entry = entry
        sdm_model = entry.load() if entry else None
        if entry and not meta.get("sdm"):
            meta["sdm"] = entry.name
        self.ws = Workspace(model, sdm_model)
        self._val_cache: tuple[Any, dict] | None = None

    @property
    def id(self) -> str:
        return self.meta["id"]

    # --- persistence --------------------------------------------------------------
    def save(self) -> None:
        mpath = self.dir / "model.face"
        if mpath.exists():
            shutil.copyfile(mpath, self.dir / "model.face.bak")
        write_face(self.model, mpath)
        self.meta["modified"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        self.save_meta()

    def save_meta(self) -> None:
        tmp = self.dir / "project.json.tmp"
        tmp.write_text(json.dumps(self.meta, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.dir / "project.json")

    # --- model access ---------------------------------------------------------------
    def data_model(self) -> Element:
        return self.model.data_models()[0]

    def package(self, level: str) -> Element:
        """Default top-level package for a level (cdm/ldm/pdm)."""
        feat = {"conceptual": "cdm", "logical": "ldm", "platform": "pdm"}[level]
        dm = self.data_model()
        pk = dm.child(feat)
        if pk is None:
            raise CommandError(f"{level} package가 없습니다.", f"No {level} package.")
        return pk

    # --- commands -------------------------------------------------------------------
    def execute(self, label: str, commands: list[dict]) -> ApplyResult:
        with self.lock:
            res = apply_commands(self.ws, commands)
            self.history.push(label or "편집", res.changes)
            self._val_cache = None
            self.save()
            return res

    def undo(self) -> str | None:
        with self.lock:
            if not self.history.undo_stack:
                return None
            label, changes = self.history.undo_stack.pop()
            self.model.revert(changes)
            self.history.redo_stack.append((label, changes))
            self.ws.invalidate()
            self._val_cache = None
            self.save()
            return label

    def redo(self) -> str | None:
        with self.lock:
            if not self.history.redo_stack:
                return None
            label, changes = self.history.redo_stack.pop()
            self.model.replay(changes)
            self.history.undo_stack.append((label, changes))
            self.ws.invalidate()
            self._val_cache = None
            self.save()
            return label

    # --- validation -----------------------------------------------------------------
    def rule_settings(self, base: dict) -> dict:
        s = dict(base)
        s.update(self.meta.get("rules", {}))
        s["scope"] = self.meta.get("scope", "all")
        return s

    def validation(self, base_settings: dict) -> dict:
        key = (self.model.version, json.dumps(self.rule_settings(base_settings), sort_keys=True),
               json.dumps(self.meta.get("notes", {}), sort_keys=True))
        if self._val_cache and self._val_cache[0] == key:
            return self._val_cache[1]
        res = validate(self.ws, self.rule_settings(base_settings), self.meta.get("notes", {}))
        res["version"] = self.model.version
        self._val_cache = (key, res)
        return res

    # --- notes / layout ----------------------------------------------------------------
    def set_note(self, kind: str, el_id: str, value: Any) -> None:
        notes = self.meta.setdefault("notes", {}).setdefault(kind, {})
        if value in (None, "", False):
            notes.pop(el_id, None)
        else:
            notes[el_id] = value
        self._val_cache = None
        self.save_meta()

    def summary(self) -> dict:
        return {**{k: v for k, v in self.meta.items() if k not in ("layout",)},
                "elementCount": len(self.model.index), "sdmInfo": self.sdm_entry.info() if self.sdm_entry else None,
                "history": self.history.state(), "version": self.model.version}


class ProjectManager:
    def __init__(self, home: Path, library: SdmLibrary):
        self.home = home
        self.root = home / "projects"
        self.root.mkdir(parents=True, exist_ok=True)
        self.library = library
        self.open_projects: dict[str, Project] = {}
        self.lock = threading.Lock()

    def list(self) -> list[dict]:
        out = []
        for d in sorted(self.root.iterdir()):
            pj = d / "project.json"
            if d.is_dir() and pj.exists():
                try:
                    m = json.loads(pj.read_text(encoding="utf-8"))
                    out.append({k: m.get(k) for k in ("id", "title", "name", "kind", "sdm", "created", "modified")})
                except (OSError, ValueError):
                    continue
        out.sort(key=lambda m: m.get("modified") or "", reverse=True)
        return out

    def _new_dir(self, title: str) -> tuple[str, Path]:
        base = _SLUG.sub("-", to_identifier(title).lower())[:40] or "project"
        pid = f"{base}-{uuid.uuid4().hex[:6]}"
        d = self.root / pid
        d.mkdir(parents=True)
        return pid, d

    def create(self, title: str, kind: str = "DSDM", sdm: str | None = None, description: str = "",
               model: Model | None = None) -> Project:
        name = to_identifier(title)
        pid, d = self._new_dir(title)
        now = time.strftime("%Y-%m-%dT%H:%M:%S")
        entry = self.library.get(sdm)
        meta = {"id": pid, "title": title or name, "name": name, "kind": kind if kind in ("DSDM", "USM") else "DSDM",
                "description": description, "sdm": entry.name if entry else None, "created": now, "modified": now,
                "scope": "all", "notes": {"downselect": {}}, "layout": {}, "rules": {}}
        model = model or new_architecture_model(name, description)
        proj = Project(d, meta, model, self.library)
        proj.save()
        with self.lock:
            self.open_projects[pid] = proj
        return proj

    def open(self, pid: str) -> Project:
        with self.lock:
            if pid in self.open_projects:
                return self.open_projects[pid]
        d = self.root / pid
        if not (d / "project.json").exists() or not re.fullmatch(r"[a-zA-Z0-9_-]+", pid):
            raise KeyError(pid)
        meta = json.loads((d / "project.json").read_text(encoding="utf-8"))
        mpath = d / "model.face"
        try:
            model, _ = read_face(mpath)
        except Exception:
            bak = d / "model.face.bak"
            if not bak.exists():
                raise
            model, _ = read_face(bak)  # crash recovery
        proj = Project(d, meta, model, self.library)
        with self.lock:
            self.open_projects[pid] = proj
        return proj

    def delete(self, pid: str) -> None:
        proj_dir = self.root / pid
        if not proj_dir.exists() or not re.fullmatch(r"[a-zA-Z0-9_-]+", pid):
            raise KeyError(pid)
        trash = self.home / "trash"
        trash.mkdir(exist_ok=True)
        shutil.move(str(proj_dir), str(trash / f"{pid}-{int(time.time())}"))
        with self.lock:
            self.open_projects.pop(pid, None)

    def import_face(self, data: bytes, title: str | None, sdm: str | None, kind: str = "USM") -> tuple[Project, dict]:
        model, report = read_face(data)
        entry = self.library.get(sdm)
        stripped = 0
        if entry is not None:
            stripped = strip_sdm_content(model, entry.load())
        if not model.data_models():
            raise CommandError("가져온 파일에 DataModel이 없습니다.", "Imported file has no DataModel.")
        dm = model.data_models()[0]
        have = {c.feature for c in dm.children()}
        for feat, typ, suffix in (("cdm", "datamodel.ConceptualDataModel", "Conceptual"),
                                  ("ldm", "datamodel.LogicalDataModel", "Logical"),
                                  ("pdm", "datamodel.PlatformDataModel", "Platform")):
            if feat not in have:
                pkg = Element(new_id(), typ, {"name": f"{to_identifier(dm.name)}_{suffix}", "description": ""})
                model.insert(dm, feat, pkg)
        model.reindex()
        proj = self.create(title or dm.name or "Imported", kind, sdm, model=model)
        rep = report.to_dict()
        rep["strippedSdmElements"] = stripped
        return proj, rep
